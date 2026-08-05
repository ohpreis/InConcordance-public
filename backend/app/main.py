from __future__ import annotations

import asyncio
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import cors_origins, static_dir_ready

from .db import get_conn, init_db, json_dumps, json_loads, row_to_dict, rows_to_dicts, utcnow
from .models import (
    AskIn,
    ExploreLibraryPromptIn,
    LibraryExportIn,
    LibraryIn,
    LibraryRerunIn,
    LlmConnectionIn,
    ProjectIn,
    QuotePinIn,
    QuotePinUpdateIn,
    QuoteUpdateIn,
    ResetResearchIn,
    SavedAnswerCreateIn,
    SavedAnswerUpdateIn,
    TestConnectionIn,
)
from .services.ask import answer_library_question
from .services.consult import answer_consult_question
from .services.explore import answer_explore_question, regenerate_library_prompt
from .services.export import build_export_payload, build_library_stats, write_library_export
from .services.insights import infer_newspapers, infer_people, infer_topics
from .services.llm import generate_search_plan, normalize_plan, test_connection
from .services.library_summary import attach_library_counts, build_summary_display
from .services.loc import LocClient, library_title_from_plan, sample_articles
from .services.quotes import enrich_articles_with_quotable_passages, parse_quote_context


STALE_RUN_MESSAGE = (
    "Interrupted — the server stopped before this run finished (restart, crash, or reload). "
    "Delete this run or start a new library research."
)


init_db()


@asynccontextmanager
async def app_lifespan(_app: FastAPI):
    reconcile_stale_runs()
    yield


app = FastAPI(title="InConcordance API", version="0.1.0", lifespan=app_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/llm-connections")
def list_llm_connections() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM llm_connections ORDER BY is_active DESC, updated_at DESC"
        ).fetchall()
    return [mask_connection(row_to_dict(row)) for row in rows]


@app.post("/llm-connections/test")
async def test_llm_connection(payload: TestConnectionIn) -> dict[str, Any]:
    body = payload.model_dump()
    connection_id = body.pop("connection_id", None)
    api_key = (body.get("api_key") or "").strip() or None
    if not api_key and connection_id:
        existing = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
        if existing:
            api_key = existing.get("api_key")
    body["api_key"] = api_key
    return await test_connection(body)


@app.post("/llm-connections")
def create_llm_connection(payload: LlmConnectionIn) -> dict[str, Any]:
    existing = fetch_one(
        "SELECT * FROM llm_connections WHERE provider = ?",
        (payload.provider,),
    )
    if existing:
        return update_llm_connection(existing["id"], payload)

    now = utcnow()
    connection_id = new_id()
    api_key = (payload.api_key or "").strip() or None
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO llm_connections (
                id, provider, name, base_url, model, api_key, context_window,
                is_active, connected, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                connection_id,
                payload.provider,
                payload.name,
                payload.base_url,
                payload.model,
                api_key,
                resolve_context_window(payload),
                0,
                1,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM llm_connections WHERE id = ?", (connection_id,)).fetchone()
    if not has_active_connection():
        activate_connection(connection_id)
    row = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    return mask_connection(row_to_dict(row))


@app.put("/llm-connections/{connection_id}")
def update_llm_connection(connection_id: str, payload: LlmConnectionIn) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Connection not found")

    incoming_key = (payload.api_key or "").strip()
    api_key = incoming_key if incoming_key else existing.get("api_key")
    now = utcnow()
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE llm_connections
            SET provider = ?, name = ?, base_url = ?, model = ?, api_key = ?,
                context_window = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.provider,
                payload.name,
                payload.base_url,
                payload.model,
                api_key,
                resolve_context_window(payload),
                now,
                connection_id,
            ),
        )
        row = conn.execute("SELECT * FROM llm_connections WHERE id = ?", (connection_id,)).fetchone()
    row = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    return mask_connection(row_to_dict(row))


@app.post("/llm-connections/{connection_id}/activate")
def activate_llm_connection(connection_id: str) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Connection not found")
    activate_connection(connection_id)
    row = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    return mask_connection(row_to_dict(row))


@app.delete("/llm-connections/{connection_id}")
def delete_llm_connection(connection_id: str) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM llm_connections WHERE id = ?", (connection_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Connection not found")

    was_active = bool(existing.get("is_active"))
    with get_conn() as conn:
        conn.execute("DELETE FROM llm_connections WHERE id = ?", (connection_id,))

    if was_active:
        replacement = fetch_one(
            "SELECT * FROM llm_connections ORDER BY updated_at DESC LIMIT 1"
        )
        if replacement:
            activate_connection(replacement["id"])

    return {"ok": True, "deleted_id": connection_id}


RESET_RESEARCH_TOKEN = "RESET"


@app.post("/admin/reset-research")
def reset_research(payload: ResetResearchIn) -> dict[str, Any]:
    if payload.confirm != RESET_RESEARCH_TOKEN:
        raise HTTPException(
            status_code=400,
            detail=f'Type {RESET_RESEARCH_TOKEN} to confirm a full research reset.',
        )

    projects = fetch_all("SELECT * FROM projects")
    folder_paths = _unique_project_folders(projects)

    with get_conn() as conn:
        conn.execute("DELETE FROM projects")

    folder_results = [_remove_project_folder(path) for path in folder_paths]
    removed = [item for item in folder_results if item["removed"]]
    errors = [item for item in folder_results if item["error"]]

    return {
        "projects_removed": len(projects),
        "folders_removed": removed,
        "folder_errors": errors,
        "llm_connections_preserved": True,
    }


@app.get("/projects")
def list_projects() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM projects WHERE archived_at IS NULL ORDER BY created_at DESC"
        ).fetchall()
    return rows_to_dicts(rows)


@app.get("/projects/archived")
def list_archived_projects() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM projects WHERE archived_at IS NOT NULL ORDER BY archived_at DESC"
        ).fetchall()
    return rows_to_dicts(rows)


@app.post("/projects")
def create_project(payload: ProjectIn) -> dict[str, Any]:
    project_id = new_id()
    now = utcnow()
    if payload.folder:
        folder = Path(payload.folder).expanduser()
    else:
        folder = default_project_folder_path(payload.title, project_id)
    try:
        ensure_project_folder(folder, payload.title, payload.description, project_id)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Could not create project folder: {exc}") from exc

    folder_str = store_folder_path(folder)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO projects (id, title, description, folder, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (project_id, payload.title, payload.description, folder_str, now, now),
        )
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return row_to_dict(row)


@app.get("/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    project = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@app.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    project = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    libraries = fetch_all("SELECT id FROM libraries WHERE project_id = ?", (project_id,))
    library_ids = [row["id"] for row in libraries]
    folder_result: dict[str, Any] | None = None
    library_folder_results: list[dict[str, Any]] = []

    if project.get("folder"):
        if folder_used_by_other_projects(project["folder"], project_id):
            library_folder_results = remove_project_library_dirs(project["folder"], library_ids)
            folder_result = {
                "path": store_folder_path(Path(project["folder"])),
                "removed": False,
                "shared": True,
            }
        else:
            folder_result = _remove_project_folder(Path(project["folder"]).expanduser())
            folder_result["shared"] = False

    with get_conn() as conn:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    return {
        "deleted": True,
        "project_id": project_id,
        "libraries_removed": len(libraries),
        "library_folders": library_folder_results,
        "folder": folder_result,
    }


@app.post("/projects/{project_id}/archive")
def archive_project(project_id: str) -> dict[str, Any]:
    project = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.get("archived_at"):
        return project

    running = fetch_one(
        """
        SELECT id FROM libraries
        WHERE project_id = ? AND status = 'running'
        LIMIT 1
        """,
        (project_id,),
    )
    if running:
        raise HTTPException(
            status_code=400,
            detail="Cancel in-progress library runs before archiving this project.",
        )

    now = utcnow()
    with get_conn() as conn:
        conn.execute(
            "UPDATE projects SET archived_at = ?, updated_at = ? WHERE id = ?",
            (now, now, project_id),
        )
    updated = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    return updated or project


@app.post("/projects/{project_id}/unarchive")
def unarchive_project(project_id: str) -> dict[str, Any]:
    project = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.get("archived_at"):
        return project

    now = utcnow()
    with get_conn() as conn:
        conn.execute(
            "UPDATE projects SET archived_at = NULL, updated_at = ? WHERE id = ?",
            (now, project_id),
        )
    updated = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    return updated or project


@app.post("/libraries/{library_id}/cancel")
def cancel_library_run(library_id: str) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    if library["status"] != "running":
        raise HTTPException(status_code=400, detail="This library run is not in progress")

    now = utcnow()
    with get_conn() as conn:
        conn.execute(
            "UPDATE libraries SET status = ?, summary = ?, updated_at = ? WHERE id = ?",
            ("failed", STALE_RUN_MESSAGE, now, library_id),
        )
        conn.execute(
            """
            UPDATE jobs
            SET status = 'failed', step = 'Cancelled', progress = 0, error = ?, updated_at = ?
            WHERE library_id = ? AND status = 'running'
            """,
            (STALE_RUN_MESSAGE, now, library_id),
        )
    job = fetch_one("SELECT * FROM jobs WHERE library_id = ? ORDER BY created_at DESC LIMIT 1", (library_id,))
    return {
        "library_id": library_id,
        "library_status": "failed",
        "job": job,
    }


@app.post("/libraries/{library_id}/rerun", status_code=202)
async def rerun_library(library_id: str, payload: LibraryRerunIn | None = None) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    if library["status"] == "running":
        raise HTTPException(status_code=400, detail="This library run is already in progress")
    if not library_can_rerun(library):
        raise HTTPException(
            status_code=400,
            detail="Only failed runs or completed runs with no articles can be rerun.",
        )

    project = require_active_project(library["project_id"])
    clear_library_research_data(library_id, project["folder"])

    job_id = new_id()
    now = utcnow()
    overrides = payload or LibraryRerunIn()
    library = apply_rerun_overrides(library, overrides)
    research_payload = library_research_payload(library, overrides.max_results)
    mode = "live" if research_payload.live_fetch else "sample"

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE libraries
            SET title = ?, prompt = ?, mode = ?, status = ?, summary = ?, search_plan_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                library["title"],
                research_payload.prompt,
                mode,
                "running",
                "",
                json_dumps({}),
                now,
                library_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO jobs (id, library_id, status, step, progress, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, library_id, "running", "Starting research", 5, now, now),
        )

    asyncio.create_task(
        run_library_build(
            library["project_id"],
            library_id,
            job_id,
            research_payload,
            project["folder"],
        )
    )
    job = fetch_one("SELECT * FROM jobs WHERE id = ?", (job_id,))
    return {
        "library_id": library_id,
        "status": "running",
        "job": job,
    }


@app.get("/projects/{project_id}/libraries")
def list_project_libraries(project_id: str) -> list[dict[str, Any]]:
    require_active_project(project_id)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM libraries WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    libraries = rows_to_dicts(rows)
    for library in libraries:
        library["search_plan"] = json_loads(library.pop("search_plan_json", None), {})
    attach_library_counts(libraries)
    return libraries


@app.post("/projects/{project_id}/libraries", status_code=202)
async def create_library(project_id: str, payload: LibraryIn) -> dict[str, Any]:
    project = require_active_project(project_id)

    library_id = new_id()
    job_id = new_id()
    now = utcnow()
    title = (payload.title or "").strip() or "Research run"
    mode = "live" if payload.live_fetch else "sample"
    library_dir = Path(project["folder"]) / "libraries" / library_id
    raw_dir = library_dir / "raw"

    try:
        raw_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Could not create library folder: {exc}") from exc

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO libraries (
                id, project_id, title, prompt, source, status, mode, summary,
                search_plan_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                library_id,
                project_id,
                title,
                payload.prompt,
                payload.source,
                "running",
                mode,
                "",
                json_dumps({}),
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO jobs (id, library_id, status, step, progress, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, library_id, "running", "Starting research", 5, now, now),
        )

    asyncio.create_task(run_library_build(project_id, library_id, job_id, payload, project["folder"]))
    job = fetch_one("SELECT * FROM jobs WHERE id = ?", (job_id,))
    return {
        "library_id": library_id,
        "status": "running",
        "job": job,
    }


async def run_library_build(
    project_id: str,
    library_id: str,
    job_id: str,
    payload: LibraryIn,
    project_folder: str,
) -> None:
    connection = fetch_active_connection()
    mode = "live" if payload.live_fetch else "sample"
    library_dir = Path(project_folder) / "libraries" / library_id
    raw_dir = library_dir / "raw"
    fetch_stats: dict[str, Any] = {}

    try:
        update_job(job_id, "running", "Building search plan", 15)
        if payload.search_plan and payload.search_plan.get("query_terms"):
            plan = normalize_plan(payload.prompt, payload.search_plan, generated_by="explore")
        else:
            plan = await generate_search_plan(payload.prompt, connection)
        plan["download"]["max_results"] = payload.max_results
        title = (payload.title or "").strip() or library_title_from_plan(plan)

        with get_conn() as conn:
            conn.execute(
                """
                UPDATE libraries
                SET title = ?, search_plan_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, json_dumps(plan), utcnow(), library_id),
            )

        if payload.live_fetch:
            update_job(job_id, "running", "Searching Chronicling America", 35)
            articles, request_logs, fetch_stats = await LocClient().search_chronicling_america(
                plan,
                max_results=payload.max_results,
                raw_dir=raw_dir,
            )
            store_request_logs(library_id, request_logs)
            update_job(job_id, "running", "Fetching article details", 60)
        else:
            update_job(job_id, "running", "Loading sample articles", 40)
            articles = sample_articles(plan)

        update_job(job_id, "running", "Suggesting quotable passages", 72)
        articles = await enrich_articles_with_quotable_passages(articles, connection, plan)

        update_job(job_id, "running", "Saving to library", 85)
        store_articles(library_id, articles)

        update_job(job_id, "running", "Finalizing library", 95)
        summary = build_summary(articles, plan, mode, fetch_stats=fetch_stats)
        with get_conn() as conn:
            conn.execute(
                "UPDATE libraries SET status = ?, summary = ?, updated_at = ? WHERE id = ?",
                ("complete", summary, utcnow(), library_id),
            )
        update_job(job_id, "complete", "Complete", 100)
    except Exception as exc:  # noqa: BLE001
        with get_conn() as conn:
            conn.execute(
                "UPDATE libraries SET status = ?, summary = ?, updated_at = ? WHERE id = ?",
                ("failed", str(exc), utcnow(), library_id),
            )
        update_job(job_id, "failed", "Failed", 100, error=str(exc))


@app.get("/libraries/{library_id}/job")
def get_library_job(library_id: str) -> dict[str, Any]:
    library = fetch_one("SELECT id, status, title FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    job = fetch_one("SELECT * FROM jobs WHERE library_id = ? ORDER BY created_at DESC LIMIT 1", (library_id,))
    if not job:
        raise HTTPException(status_code=404, detail="No job found for this library")

    return {
        "library_id": library_id,
        "library_status": library["status"],
        "library_title": library["title"],
        "job": job,
    }


@app.delete("/libraries/{library_id}")
def delete_library(library_id: str) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    project = fetch_one("SELECT * FROM projects WHERE id = ?", (library["project_id"],))
    folder_result: dict[str, Any] | None = None
    if project:
        library_dir = _library_folder_path(project["folder"], library_id)
        if library_dir:
            folder_result = _remove_project_folder(library_dir)

    with get_conn() as conn:
        conn.execute("DELETE FROM libraries WHERE id = ?", (library_id,))

    return {
        "deleted": True,
        "library_id": library_id,
        "folder": folder_result,
    }


@app.post("/libraries/{library_id}/suggest-quotes")
async def suggest_library_quotes(library_id: str) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    if library["status"] == "running":
        raise HTTPException(status_code=400, detail="Library research is still in progress")

    articles = fetch_all("SELECT * FROM articles WHERE library_id = ? ORDER BY published_date, newspaper", (library_id,))
    if not articles:
        raise HTTPException(status_code=400, detail="No articles in this library yet")

    for article in articles:
        article["metadata"] = json_loads(article.pop("metadata_json", None), {})

    connection = fetch_active_connection()
    plan = json_loads(library.get("search_plan_json"), {})
    enriched = await enrich_articles_with_quotable_passages(articles, connection, plan)

    with get_conn() as conn:
        conn.execute("DELETE FROM quote_candidates WHERE library_id = ?", (library_id,))
    for article in enriched:
        article_id = article["id"]
        store_quotes_for_article(library_id, article_id, article.get("quotes", []))

    count_row = fetch_one(
        "SELECT COUNT(*) AS count FROM quote_candidates WHERE library_id = ?",
        (library_id,),
    )
    quote_count = int(count_row["count"]) if count_row else 0
    return {
        "library_id": library_id,
        "quote_count": quote_count,
        "articles_processed": len(enriched),
        "used_llm": bool(connection),
    }


@app.patch("/quotes/{quote_id}")
def update_quote(quote_id: str, payload: QuoteUpdateIn) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM quote_candidates WHERE id = ?", (quote_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Quote not found")

    updates: dict[str, Any] = {}
    original_quote = (existing.get("original_quote") or existing["quote"] or "").strip()
    current_status = existing.get("verification_status") or "suggested"

    if payload.quote is not None:
        updates["quote"] = payload.quote
        if not (existing.get("original_quote") or "").strip():
            updates["original_quote"] = existing["quote"]
        if payload.quote.strip() != original_quote:
            if payload.verification_status is None:
                updates["verification_status"] = "edited"
        elif payload.verification_status is None and current_status == "edited":
            updates["verification_status"] = "verified"

    if payload.speaker is not None:
        updates["speaker"] = payload.speaker.strip() or "Unknown speaker"

    if payload.verification_status is not None:
        updates["verification_status"] = payload.verification_status
        if payload.verification_status == "verified":
            updates["verified_at"] = utcnow()
        elif payload.verification_status in {"suggested", "rejected"}:
            updates["verified_at"] = None

    if not updates:
        return fetch_quote_with_article(quote_id)

    set_clause = ", ".join(f"{column} = ?" for column in updates)
    values = list(updates.values()) + [quote_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE quote_candidates SET {set_clause} WHERE id = ?", values)

    return fetch_quote_with_article(quote_id)


QUOTE_SELECT_WITH_ARTICLE = """
    SELECT quote_candidates.*, articles.title AS article_title, articles.newspaper,
           articles.published_date, articles.page_label, articles.source_url,
           quote_pins.id AS pin_id, quote_pins.note AS pin_note, quote_pins.tags_json AS pin_tags_json
    FROM quote_candidates
    JOIN articles ON articles.id = quote_candidates.article_id
    LEFT JOIN quote_pins ON quote_pins.quote_id = quote_candidates.id
        AND quote_pins.library_id = quote_candidates.library_id
"""


@app.post("/libraries/{library_id}/pins")
def create_quote_pin(library_id: str, payload: QuotePinIn) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    quote = fetch_one(
        "SELECT * FROM quote_candidates WHERE id = ? AND library_id = ?",
        (payload.quote_id, library_id),
    )
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found in this library")

    existing = fetch_one(
        "SELECT id FROM quote_pins WHERE library_id = ? AND quote_id = ?",
        (library_id, payload.quote_id),
    )
    if existing:
        return fetch_pin_with_quote(existing["id"])

    now = utcnow()
    pin_id = new_id()
    tags = [tag.strip() for tag in payload.tags if tag.strip()]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO quote_pins (id, library_id, quote_id, note, tags_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (pin_id, library_id, payload.quote_id, payload.note.strip(), json_dumps(tags), now, now),
        )
    return fetch_pin_with_quote(pin_id)


@app.patch("/pins/{pin_id}")
def update_quote_pin(pin_id: str, payload: QuotePinUpdateIn) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM quote_pins WHERE id = ?", (pin_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Pin not found")

    updates: dict[str, Any] = {"updated_at": utcnow()}
    if payload.note is not None:
        updates["note"] = payload.note.strip()
    if payload.tags is not None:
        updates["tags_json"] = json_dumps([tag.strip() for tag in payload.tags if tag.strip()])

    set_clause = ", ".join(f"{column} = ?" for column in updates)
    values = list(updates.values()) + [pin_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE quote_pins SET {set_clause} WHERE id = ?", values)
    return fetch_pin_with_quote(pin_id)


@app.delete("/pins/{pin_id}")
def delete_quote_pin(pin_id: str) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM quote_pins WHERE id = ?", (pin_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Pin not found")
    with get_conn() as conn:
        conn.execute("DELETE FROM quote_pins WHERE id = ?", (pin_id,))
    return {"deleted": True, "pin_id": pin_id, "quote_id": existing["quote_id"]}


@app.get("/libraries/{library_id}/pins")
def list_library_pins(library_id: str) -> list[dict[str, Any]]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    pin_rows = fetch_all(
        "SELECT id FROM quote_pins WHERE library_id = ? ORDER BY updated_at DESC",
        (library_id,),
    )
    return [fetch_pin_with_quote(row["id"]) for row in pin_rows]


@app.post("/libraries/{library_id}/saved-answers")
def create_saved_answer(library_id: str, payload: SavedAnswerCreateIn) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    now = utcnow()
    answer_id = new_id()
    tags = [tag.strip() for tag in payload.tags if tag.strip()]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO library_saved_answers (
                id, library_id, question, answer_text, copy_text, sources_json, mode,
                citation_notice, note, tags_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                answer_id,
                library_id,
                payload.question.strip(),
                payload.answer_text.strip(),
                payload.copy_text.strip(),
                json_dumps(payload.sources),
                payload.mode,
                payload.citation_notice,
                payload.note.strip(),
                json_dumps(tags),
                now,
                now,
            ),
        )
    return fetch_saved_answer(answer_id)


@app.get("/libraries/{library_id}/saved-answers")
def list_saved_answers(library_id: str) -> list[dict[str, Any]]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    rows = fetch_all(
        "SELECT id FROM library_saved_answers WHERE library_id = ? ORDER BY created_at DESC",
        (library_id,),
    )
    return [fetch_saved_answer(row["id"]) for row in rows]


@app.patch("/saved-answers/{answer_id}")
def update_saved_answer(answer_id: str, payload: SavedAnswerUpdateIn) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM library_saved_answers WHERE id = ?", (answer_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Saved answer not found")

    updates: dict[str, Any] = {"updated_at": utcnow()}
    if payload.note is not None:
        updates["note"] = payload.note.strip()
    if payload.tags is not None:
        updates["tags_json"] = json_dumps([tag.strip() for tag in payload.tags if tag.strip()])

    set_clause = ", ".join(f"{column} = ?" for column in updates)
    values = list(updates.values()) + [answer_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE library_saved_answers SET {set_clause} WHERE id = ?", values)
    return fetch_saved_answer(answer_id)


@app.delete("/saved-answers/{answer_id}")
def delete_saved_answer(answer_id: str) -> dict[str, Any]:
    existing = fetch_one("SELECT * FROM library_saved_answers WHERE id = ?", (answer_id,))
    if not existing:
        raise HTTPException(status_code=404, detail="Saved answer not found")
    with get_conn() as conn:
        conn.execute("DELETE FROM library_saved_answers WHERE id = ?", (answer_id,))
    return {"deleted": True, "answer_id": answer_id}


@app.post("/libraries/{library_id}/export")
def export_library_research(library_id: str, payload: LibraryExportIn) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    project = fetch_one("SELECT * FROM projects WHERE id = ?", (library["project_id"],))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    articles = fetch_all(
        "SELECT * FROM articles WHERE library_id = ? ORDER BY published_date, newspaper",
        (library_id,),
    )
    quotes = fetch_all(
        f"""
        {QUOTE_SELECT_WITH_ARTICLE}
        WHERE quote_candidates.library_id = ?
        ORDER BY quote_candidates.confidence DESC
        """,
        (library_id,),
    )
    plan = json_loads(library.get("search_plan_json"), {})
    stats = build_library_stats(articles, plan)
    stats["quote_count"] = len(quotes)

    decorated_quotes = [decorate_quote_row(quote) for quote in quotes]
    saved_answers = fetch_all(
        "SELECT id FROM library_saved_answers WHERE library_id = ? ORDER BY created_at DESC",
        (library_id,),
    )
    saved_answer_rows = [fetch_saved_answer(row["id"]) for row in saved_answers]
    export_payload = build_export_payload(
        project=project,
        library=library,
        articles=articles,
        quotes=decorated_quotes,
        saved_answers=saved_answer_rows,
        stats=stats,
        plan=plan,
        verified_only=payload.verified_only,
        pins_only=payload.pins_only,
    )

    project_folder = Path(project["folder"]).expanduser()
    if not project_folder.exists():
        raise HTTPException(status_code=400, detail="Project folder does not exist on disk")

    paths = write_library_export(project_folder, library_id, export_payload)
    return {
        "quote_count": export_payload["quote_count"],
        "saved_answer_count": export_payload["saved_answer_count"],
        "verified_only": payload.verified_only,
        "pins_only": payload.pins_only,
        **paths,
    }


@app.get("/libraries/{library_id}/overview")
def get_library_overview(library_id: str) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    articles = fetch_all("SELECT * FROM articles WHERE library_id = ? ORDER BY published_date, newspaper", (library_id,))
    quotes = fetch_all(
        f"""
        {QUOTE_SELECT_WITH_ARTICLE}
        WHERE quote_candidates.library_id = ?
        ORDER BY quote_candidates.confidence DESC
        """,
        (library_id,),
    )
    job = fetch_one("SELECT * FROM jobs WHERE library_id = ? ORDER BY created_at DESC LIMIT 1", (library_id,))

    plan = json_loads(library.pop("search_plan_json", None), {})
    library["search_plan"] = plan
    library["article_count"] = len(articles)
    library["quote_count"] = len(quotes)
    library["summary_display"] = build_summary_display(library)
    for article in articles:
        article["metadata"] = json_loads(article.pop("metadata_json", None), {})

    quotes = [decorate_quote_row(quote) for quote in quotes]

    return {
        "library": library,
        "articles": articles,
        "quotes": quotes,
        "job": job,
        "stats": {
            "article_count": len(articles),
            "quote_count": len(quotes),
            "pin_count": sum(1 for quote in quotes if quote.get("pinned")),
            "saved_answer_count": int(
                (
                    fetch_one(
                        "SELECT COUNT(*) AS count FROM library_saved_answers WHERE library_id = ?",
                        (library_id,),
                    )
                    or {"count": 0}
                )["count"]
            ),
            "query_terms": plan.get("query_terms", []),
            "people": infer_people(articles, plan),
            "dates": sorted({article["published_date"] for article in articles if article["published_date"]}),
            "topics": infer_topics(articles, plan),
            "newspapers": infer_newspapers(articles),
        },
    }


@app.get("/libraries/{library_id}/articles")
def list_library_articles(library_id: str) -> list[dict[str, Any]]:
    rows = fetch_all("SELECT * FROM articles WHERE library_id = ? ORDER BY published_date, newspaper", (library_id,))
    for row in rows:
        row["metadata"] = json_loads(row.pop("metadata_json", None), {})
    return rows


@app.get("/articles/{article_id}")
def get_article(article_id: str) -> dict[str, Any]:
    article = fetch_one("SELECT * FROM articles WHERE id = ?", (article_id,))
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    article["metadata"] = json_loads(article.pop("metadata_json", None), {})
    raw_quotes = fetch_all("SELECT * FROM quote_candidates WHERE article_id = ?", (article_id,))
    article["quotes"] = [decorate_quote_row(quote) for quote in raw_quotes]
    return article


@app.post("/research/explore")
async def explore_research(payload: AskIn) -> dict[str, Any]:
    connection = fetch_active_connection()
    return await answer_explore_question(payload.question, connection)


@app.post("/research/consult")
async def consult_research(payload: AskIn) -> dict[str, Any]:
    connection = fetch_active_connection()
    return await answer_consult_question(payload.question, connection)


@app.post("/research/explore/library-prompt")
async def explore_library_prompt(payload: ExploreLibraryPromptIn) -> dict[str, Any]:
    connection = fetch_active_connection()
    return await regenerate_library_prompt(payload.question, payload.exploration, connection)


@app.post("/libraries/{library_id}/ask")
async def ask_library(library_id: str, payload: AskIn) -> dict[str, Any]:
    library = fetch_one("SELECT * FROM libraries WHERE id = ?", (library_id,))
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")

    articles = fetch_all("SELECT * FROM articles WHERE library_id = ? ORDER BY published_date, newspaper", (library_id,))
    if not articles:
        return {
            "answer": "This library does not have articles yet.",
            "sources": [],
            "mode": "empty",
        }

    quotes = fetch_all(
        f"""
        {QUOTE_SELECT_WITH_ARTICLE}
        WHERE quote_candidates.library_id = ?
          AND quote_candidates.verification_status != 'rejected'
        ORDER BY quote_candidates.confidence DESC
        LIMIT 20
        """,
        (library_id,),
    )
    quotes = [decorate_quote_row(quote) for quote in quotes]
    plan = json_loads(library.get("search_plan_json"), {})
    connection = fetch_active_connection()
    return await answer_library_question(
        payload.question,
        library=library,
        articles=articles,
        quotes=quotes,
        plan=plan,
        connection=connection,
    )


def decorate_quote_row(quote: dict[str, Any]) -> dict[str, Any]:
    row = dict(quote)
    meta = parse_quote_context(row.get("context", ""))
    row["extraction_method"] = meta["method"]
    row["verification_note"] = meta["note"]
    row["verification_status"] = row.get("verification_status") or "suggested"
    original = (row.get("original_quote") or row.get("quote") or "").strip()
    row["original_quote"] = original
    row["is_edited"] = row["verification_status"] == "edited" or row.get("quote", "").strip() != original
    row = apply_pin_fields(row)
    return row


def apply_pin_fields(row: dict[str, Any]) -> dict[str, Any]:
    pin_id = row.pop("pin_id", None)
    pin_note = row.pop("pin_note", None)
    pin_tags_json = row.pop("pin_tags_json", None)
    row["pin_id"] = pin_id
    row["pinned"] = bool(pin_id)
    row["pin_note"] = pin_note or ""
    tags = json_loads(pin_tags_json, [])
    row["pin_tags"] = tags if isinstance(tags, list) else []
    return row


def fetch_pin_with_quote(pin_id: str) -> dict[str, Any]:
    row = fetch_one(
        """
        SELECT quote_pins.id AS pin_id, quote_pins.library_id AS pin_library_id, quote_pins.quote_id,
               quote_pins.note AS pin_note, quote_pins.tags_json AS pin_tags_json,
               quote_pins.created_at AS pin_created_at, quote_pins.updated_at AS pin_updated_at,
               quote_candidates.*, articles.title AS article_title, articles.newspaper,
               articles.published_date, articles.page_label, articles.source_url
        FROM quote_pins
        JOIN quote_candidates ON quote_candidates.id = quote_pins.quote_id
        JOIN articles ON articles.id = quote_candidates.article_id
        WHERE quote_pins.id = ?
        """,
        (pin_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Pin not found")

    quote_row = dict(row)
    quote_row["pin_id"] = row["pin_id"]
    quote_row["pin_note"] = row.get("pin_note") or ""
    quote_row["pin_tags_json"] = row.get("pin_tags_json")
    quote = decorate_quote_row(quote_row)

    return {
        "id": row["pin_id"],
        "library_id": row["pin_library_id"],
        "quote_id": row["quote_id"],
        "note": row.get("pin_note") or "",
        "tags": json_loads(row.get("pin_tags_json"), []) or [],
        "created_at": row.get("pin_created_at"),
        "updated_at": row.get("pin_updated_at"),
        "quote": quote,
    }


def fetch_quote_with_article(quote_id: str) -> dict[str, Any]:
    row = fetch_one(
        f"""
        {QUOTE_SELECT_WITH_ARTICLE}
        WHERE quote_candidates.id = ?
        """,
        (quote_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Quote not found")
    return decorate_quote_row(row)


def decorate_saved_answer(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    item["sources"] = json_loads(item.pop("sources_json", None), []) or []
    item["tags"] = json_loads(item.pop("tags_json", None), []) or []
    return item


def fetch_saved_answer(answer_id: str) -> dict[str, Any]:
    row = fetch_one("SELECT * FROM library_saved_answers WHERE id = ?", (answer_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Saved answer not found")
    return decorate_saved_answer(row)


def insert_quote_rows(
    conn: Any,
    library_id: str,
    article_id: str,
    quotes: list[dict[str, Any]],
    *,
    created_at: str,
) -> None:
    for quote in quotes:
        context = quote.get("context") or ""
        quote_text = quote["quote"]
        conn.execute(
            """
            INSERT INTO quote_candidates (
                id, library_id, article_id, quote, speaker, confidence, context, created_at,
                verification_status, original_quote, verified_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id(),
                library_id,
                article_id,
                quote_text,
                quote.get("speaker", "Unknown speaker"),
                quote.get("confidence", 0.5),
                context,
                created_at,
                "suggested",
                quote_text,
                None,
            ),
        )


def store_quotes_for_article(library_id: str, article_id: str, quotes: list[dict[str, Any]]) -> None:
    now = utcnow()
    with get_conn() as conn:
        insert_quote_rows(conn, library_id, article_id, quotes, created_at=now)


def store_articles(library_id: str, articles: list[dict[str, Any]]) -> None:
    now = utcnow()
    with get_conn() as conn:
        for article in articles:
            article_id = new_id()
            conn.execute(
                """
                INSERT INTO articles (
                    id, library_id, title, newspaper, published_date, page_label, source_url,
                    image_url, ocr_text, snippet, relevance_score, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    article_id,
                    library_id,
                    article["title"],
                    article["newspaper"],
                    article["published_date"],
                    article["page_label"],
                    article["source_url"],
                    article.get("image_url"),
                    article.get("ocr_text", ""),
                    article.get("snippet", ""),
                    article.get("relevance_score", 0),
                    json_dumps(article.get("metadata", {})),
                    now,
                ),
            )
            insert_quote_rows(conn, library_id, article_id, article.get("quotes", []), created_at=now)


def store_request_logs(library_id: str, request_logs: list[dict[str, Any]]) -> None:
    now = utcnow()
    with get_conn() as conn:
        for log in request_logs:
            request_payload = dict(log.get("request", {}))
            if log.get("kind"):
                request_payload["kind"] = log["kind"]
            conn.execute(
                """
                INSERT INTO api_requests (
                    id, library_id, provider, url, status_code, request_json,
                    response_path, error, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    library_id,
                    "loc",
                    log["url"],
                    log.get("status_code"),
                    json_dumps(request_payload),
                    log.get("response_path"),
                    log.get("error"),
                    now,
                ),
            )


def build_summary(
    articles: list[dict[str, Any]],
    plan: dict[str, Any],
    mode: str,
    *,
    fetch_stats: dict[str, Any] | None = None,
) -> str:
    if not articles:
        generated_by = plan.get("generated_by", "unknown")
        skipped = int((fetch_stats or {}).get("candidates_skipped") or 0)
        message = (
            "No articles were found for this search plan. Try broadening the terms or date range. "
            f"Search plan source: {generated_by}."
        )
        if skipped:
            message += (
                f" {skipped} Chronicling America result(s) were skipped because they did not "
                "mention the search terms in their OCR text."
            )
        return message

    terms = ", ".join(plan.get("query_terms", []))
    dates = f"{plan.get('date_start')} through {plan.get('date_end')}"
    quote_count = sum(len(article.get("quotes", [])) for article in articles)
    generated_by = plan.get("generated_by", "unknown")
    summary = (
        f"{len(articles)} articles were collected in {mode} mode for {terms}, dated {dates}. "
        f"The library currently contains {quote_count} suggested quotable passage(s). "
        f"Search plan source: {generated_by}. "
        "Text is OCR-derived from Library of Congress item records where available; "
        "verify each passage against the source page before citing."
    )

    if fetch_stats and mode == "live":
        item_errors = fetch_stats.get("item_errors", 0)
        search_errors = fetch_stats.get("search_errors", 0)
        enriched = fetch_stats.get("items_enriched", 0)
        skipped = int(fetch_stats.get("candidates_skipped") or 0)
        if enriched:
            summary += f" {enriched} article(s) were enriched with per-item loc.gov JSON."
        if skipped:
            summary += (
                f" {skipped} unrelated Chronicling America page(s) were skipped after OCR "
                "because they did not mention the search terms."
            )
        if item_errors or search_errors:
            summary += (
                f" Warning: {item_errors} item fetch error(s) and {search_errors} search page error(s); "
                "some results may use search snippets only."
            )

    return summary


def apply_rerun_overrides(library: dict[str, Any], payload: LibraryRerunIn) -> dict[str, Any]:
    updated = dict(library)
    if payload.prompt is not None:
        updated["prompt"] = payload.prompt
    if payload.title is not None:
        trimmed = payload.title.strip()
        if trimmed:
            updated["title"] = trimmed
    if payload.live_fetch is not None:
        updated["mode"] = "live" if payload.live_fetch else "sample"
    return updated


def library_can_rerun(library: dict[str, Any]) -> bool:
    if library.get("status") == "running":
        return False
    if library.get("status") == "failed":
        return True
    if library.get("status") != "complete":
        return False
    count_row = fetch_one(
        "SELECT COUNT(*) AS count FROM articles WHERE library_id = ?",
        (library["id"],),
    )
    return int((count_row or {}).get("count") or 0) == 0


def library_research_payload(library: dict[str, Any], max_results: int | None = None) -> LibraryIn:
    plan = json_loads(library.get("search_plan_json"), {})
    resolved_max = max_results
    if resolved_max is None:
        resolved_max = int((plan.get("download") or {}).get("max_results") or 25)
    return LibraryIn(
        title=library["title"],
        prompt=library["prompt"],
        source=library["source"],
        max_results=resolved_max,
        live_fetch=library["mode"] == "live",
    )


def clear_library_research_data(library_id: str, project_folder: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM quote_pins WHERE library_id = ?", (library_id,))
        conn.execute("DELETE FROM library_saved_answers WHERE library_id = ?", (library_id,))
        conn.execute("DELETE FROM api_requests WHERE library_id = ?", (library_id,))
        conn.execute("DELETE FROM quote_candidates WHERE library_id = ?", (library_id,))
        conn.execute("DELETE FROM articles WHERE library_id = ?", (library_id,))

    raw_dir = Path(project_folder) / "libraries" / library_id / "raw"
    if raw_dir.is_dir():
        for child in raw_dir.iterdir():
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)


def default_project_folder_path(title: str, project_id: str) -> Path:
    return Path.cwd() / "sample-projects" / f"{slugify(title)}-{project_id[:8]}"


def store_folder_path(folder: Path) -> str:
    try:
        return str(folder.expanduser().resolve())
    except OSError:
        return str(folder.expanduser())


def folder_used_by_other_projects(folder: str, exclude_project_id: str) -> bool:
    key = normalize_folder_key(folder)
    others = fetch_all("SELECT id, folder FROM projects WHERE id != ?", (exclude_project_id,))
    return any(normalize_folder_key(row["folder"]) == key for row in others)


def remove_project_library_dirs(project_folder: str, library_ids: list[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for library_id in library_ids:
        library_dir = _library_folder_path(project_folder, library_id)
        if library_dir:
            results.append(_remove_project_folder(library_dir))
    return results


def ensure_project_folder(folder: Path, title: str, description: str, project_id: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "libraries").mkdir(exist_ok=True)
    (folder / "files").mkdir(exist_ok=True)
    (folder / "exports").mkdir(exist_ok=True)
    manifest = folder / "project.json"
    if not manifest.exists():
        manifest.write_text(
            json_dumps(
                {
                    "id": project_id,
                    "title": title,
                    "description": description,
                    "created_by": "Research AI",
                }
            ),
            encoding="utf-8",
        )


def require_active_project(project_id: str) -> dict[str, Any]:
    project = fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.get("archived_at"):
        raise HTTPException(
            status_code=403,
            detail="Project is archived. Restore it from the project list to continue.",
        )
    return project


def fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(query, params).fetchone()
    return row_to_dict(row)


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return rows_to_dicts(rows)


def reconcile_stale_runs() -> int:
    """Mark in-progress libraries/jobs as failed after API restart (no background worker)."""
    now = utcnow()
    with get_conn() as conn:
        stale = conn.execute("SELECT id FROM libraries WHERE status = 'running'").fetchall()
        if not stale:
            return 0
        for row in stale:
            conn.execute(
                "UPDATE libraries SET status = ?, summary = ?, updated_at = ? WHERE id = ?",
                ("failed", STALE_RUN_MESSAGE, now, row["id"]),
            )
        conn.execute(
            """
            UPDATE jobs
            SET status = 'failed', step = 'Interrupted', progress = 0, error = ?, updated_at = ?
            WHERE status = 'running'
            """,
            (STALE_RUN_MESSAGE, now),
        )
    return len(stale)


def update_job(job_id: str, status: str, step: str, progress: int, error: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE jobs SET status = ?, step = ?, progress = ?, error = ?, updated_at = ? WHERE id = ?",
            (status, step, progress, error, utcnow(), job_id),
        )


def resolve_context_window(payload: LlmConnectionIn) -> int:
    if payload.provider != "self_hosted":
        return 4096
    if payload.context_window is not None:
        return payload.context_window
    return 4096


def fetch_active_connection() -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM llm_connections WHERE is_active = 1 LIMIT 1")


def has_active_connection() -> bool:
    return fetch_one("SELECT 1 AS ok FROM llm_connections WHERE is_active = 1 LIMIT 1") is not None


def activate_connection(connection_id: str) -> None:
    now = utcnow()
    with get_conn() as conn:
        conn.execute("UPDATE llm_connections SET is_active = 0")
        conn.execute(
            "UPDATE llm_connections SET is_active = 1, updated_at = ? WHERE id = ?",
            (now, connection_id),
        )


def mask_connection(connection: dict[str, Any] | None) -> dict[str, Any] | None:
    if not connection:
        return None
    masked = dict(connection)
    masked["api_key_configured"] = bool(masked.get("api_key"))
    masked.pop("api_key", None)
    masked["is_active"] = bool(masked.get("is_active"))
    if masked.get("provider") != "self_hosted":
        masked["context_window"] = None
    elif masked.get("context_window") is None:
        masked["context_window"] = 4096
    return masked


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "research-project"


def normalize_folder_key(folder: str) -> str:
    try:
        return str(Path(folder).expanduser().resolve())
    except OSError:
        return str(Path(folder).expanduser())


def _library_folder_path(project_folder: str, library_id: str) -> Path | None:
    base = Path(project_folder).expanduser()
    target = base / "libraries" / library_id
    try:
        resolved = target.resolve()
        libraries_dir = (base / "libraries").resolve()
        if libraries_dir not in resolved.parents and resolved != libraries_dir:
            return None
        if resolved.name != library_id:
            return None
    except OSError:
        return None
    return target


def _unique_project_folders(projects: list[dict[str, Any]]) -> list[Path]:
    folders: list[Path] = []
    seen: set[str] = set()
    for project in projects:
        raw = project.get("folder")
        if not raw:
            continue
        key = str(Path(raw).expanduser())
        if key in seen:
            continue
        seen.add(key)
        folders.append(Path(raw).expanduser())
    return folders


def _validate_deletable_folder(folder: Path) -> str | None:
    try:
        resolved = folder.resolve()
    except OSError as exc:
        return str(exc)

    if resolved == Path("/").resolve():
        return "Refusing to delete filesystem root"
    if resolved == Path.home().resolve():
        return "Refusing to delete home directory"
    if resolved == Path.cwd().resolve():
        return "Refusing to delete application working directory"
    return None


def _remove_project_folder(folder: Path) -> dict[str, Any]:
    entry = {"path": str(folder), "removed": False, "error": None}
    blocked = _validate_deletable_folder(folder)
    if blocked:
        entry["error"] = blocked
        return entry

    try:
        resolved = folder.resolve()
    except OSError as exc:
        entry["error"] = str(exc)
        return entry

    entry["path"] = str(resolved)
    if not resolved.exists():
        entry["removed"] = True
        return entry

    if not resolved.is_dir():
        entry["error"] = "Project folder path is not a directory"
        return entry

    try:
        shutil.rmtree(resolved)
        entry["removed"] = True
    except OSError as exc:
        entry["error"] = str(exc)

    return entry


def new_id() -> str:
    return uuid.uuid4().hex


_spa_dir = static_dir_ready()
if _spa_dir is not None:
    app.mount("/", StaticFiles(directory=_spa_dir, html=True), name="spa")
