# Backlog

Living notes for follow-up work, known MVP limitations, and checks before releases. Add items as you discover gaps; check boxes when done.

## Known limitations (current slice)

### Projects

- [x] **Unique default project folders** — Blank folder → `sample-projects/{slug}-{id[:8]}`; resolved path stored in SQLite; `project.json` includes project `id`.
- [ ] **No edit project** — UI supports create, open, and delete (not rename/folder change).
- [ ] **Projects are DB-only** — Folders on disk that were never created via `POST /projects` do not appear in “Open Project”.
- [ ] **Working directory matters** — Default project paths use `Path.cwd()` (usually the repo root when started via `npm run api`). Document or fix if the API is started from another directory.

### Libraries & research

- [ ] **Research nav opens the latest library only** — No picker when a project has multiple libraries.
- [x] **Ask library uses LLM** — Grounded Q&A over library context; keyword/pattern fallback when LLM unavailable.
- [ ] **Gemini search plans use deterministic fallback** — Connection test works; plan generation does not call Gemini yet.
- [ ] **LLM test with saved key** — Editing a connection and testing without re-entering the API key may fail for cloud providers (key is not sent back to the client).

### Security & distribution

- [ ] **API keys in SQLite** — Acceptable for local MVP; move to OS keychain before desktop distribution (Tauri).
- [ ] **No auth on local API** — Fine for localhost MVP; revisit for multi-user or networked deployments.

## Features to implement

### Navigation & settings

- [ ] Library picker on Review / Deep research steps (or in workspace header)
- [ ] Persist last-opened project/library in `localStorage` or SQLite

### Projects

- [ ] Edit project (title, description, folder)
- [x] **Reset all research** — `POST /admin/reset-research` (confirm `RESET`); removes projects/libraries from SQLite and deletes registered project folders; keeps `llm_connections`
- [x] **Delete single library run** — `DELETE /libraries/{id}`; removes DB rows (cascade) and `{project}/libraries/{id}/` on disk
- [x] **Delete single project** — `DELETE /projects/{id}`; cascades libraries/articles/quotes/jobs in SQLite and removes the registered project folder on disk (with safe-path checks)
- [x] **Safe delete when folder is shared** — Deletes per-library dirs only if another project uses the same folder; otherwise removes the whole project folder.
- [ ] Reject duplicate custom project folder paths at create (409)
- [ ] Import / register existing project folder from disk

### LLM

- [ ] Gemini-backed search plan generation
- [ ] Test connection using stored API key when the field is left blank on edit
- [ ] Optional: multiple saved connections with an explicit “active” selection

### Libraries & sources

- [x] **Export library** — Markdown + JSON research packet under `{project}/exports/`
- [x] **Live LOC search + per-item JSON** — Collection search and `loc-item-*.json` enrichment when live mode is enabled (sample remains default)
- [ ] **Local image archival** — Item JSON may include image URLs; files are not downloaded to `project/files/` yet
- [ ] Additional data sources beyond Chronicling America
- [ ] Stronger OCR / quote extraction and attribution confidence
- [x] **LLM-based “Ask library”** — Synthesized answers with source article links; bullet lists for people/themes queries.

### Platform

- [ ] Tauri desktop shell
- [ ] OS keychain integration for secrets

## Checks before calling a flow “done”

Use these as manual QA or future automated test targets.

### Create project

- [ ] `POST /projects` returns 200 and a project `id`
- [ ] Folder exists with `libraries/`, `files/`, `exports/`
- [ ] `project.json` matches title and description on first create
- [ ] Project appears in `GET /projects` and in the UI “Open Project” list
- [ ] Creating a second project with the same title behaves as documented (no silent data loss)
- [ ] Invalid or unwritable custom folder returns a clear error in the UI

### LLM setup

- [ ] Save and update (`PUT`) work after backend reload or with `api:reload`
- [ ] Test connection succeeds for Ollama and at least one cloud provider
- [ ] Top-bar **LLM** opens setup; **Save** returns to the previous section

### Create library

- [ ] Sample mode (default, live toggle off) completes without network; 3 articles in workspace
- [ ] Empty prompt rejected by API with clear error
- [ ] Live LOC mode stores `loc-search-page-*.json` and `loc-item-*.json` under `{project}/libraries/{id}/raw/`
- [ ] Live run summary mentions `generated_by`, enrichment count, and any partial fetch errors
- [ ] Live mode with very narrow dates may return zero articles and an empty-library summary (not a 500)
- [ ] Articles and quote candidates appear in workspace overview

### Navigation

- [ ] Steps disabled until prerequisites are met (connection → project → library → research)
- [ ] Research opens latest library or routes to Library if none exist

## How to use this file

1. Add new items under the right section when you notice a gap.
2. Link PRs or issues in the item text if helpful.
3. Move completed items by checking the box; optionally add a one-line “Done in …” note.
