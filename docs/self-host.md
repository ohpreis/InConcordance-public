# Self-hosting InConcordance

Run InConcordance on your own machine. All project data, libraries, and exports stay on disk under folders you choose. LLM API keys are stored in your local SQLite database (see [Security](#security)).


---

## Requirements

| Dependency | Version |
|------------|---------|
| **Node.js** | 18 or newer |
| **Python** | 3.10 or newer |
| **npm** | Included with Node |

Optional:

- **Ollama** (or another OpenAI-compatible local server) for self-hosted LLM inference
- API keys for OpenAI-compatible, Gemini, or Grok if you use cloud models

---

## Quick start

```bash
git clone <your-repo-url>
cd ResearchTool

npm run setup    # once: venv, pip, npm, .env
npm run start    # build UI + serve app at http://127.0.0.1:8000
```

Open the URL printed in the terminal (default **http://127.0.0.1:8000**).

1. Configure an **LLM** connection (Step 0 in the app).
2. Create a **project** and **library run**.
3. Review articles, verify quotes, use the **Notebook**, **export citations**.

---

## Two run modes

### Production (recommended for daily use)

Single process serves **API + built frontend** on one port:

```bash
npm run start
```

This runs `npm run build` with same-origin API URLs, then starts Uvicorn. The backend serves files from `dist/` when present.

### Development (hot reload)

Two processes — Vite on **5173**, API on **8000**:

```bash
npm run dev:all
```

Open **http://127.0.0.1:5173**. Requires `VITE_API_BASE_URL=http://127.0.0.1:8000` in `.env` (set automatically by `npm run setup`).

Individual terminals:

```bash
npm run api:reload   # backend with reload
npm run dev          # frontend
```

---

## Configuration (`.env`)

Copy from the template if needed:

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
|----------|---------|---------|
| `RESEARCH_TOOL_HOST` | `127.0.0.1` | Bind address. Use `0.0.0.0` for LAN access. |
| `RESEARCH_TOOL_PORT` | `8000` | API (and production UI) port |
| `RESEARCH_TOOL_DB` | `./data/research_tool.sqlite` | SQLite path |
| `RESEARCH_TOOL_STATIC` | `./dist` | Built frontend for production mode |
| `RESEARCH_TOOL_CORS_ORIGINS` | Vite dev URLs | Comma-separated; only needed for dev mode |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Dev only; leave empty for `npm run start` |

After changing `.env`, restart the API.

---

## What gets created on disk

```
ResearchTool/
  data/
    research_tool.sqlite    # projects, libraries, quotes, LLM settings
  sample-projects/          # default project folders (if you don't pick a path)
    {title-slug}-{id}/
      libraries/{library-id}/
      exports/              # citation Markdown + JSON
  .venv/                    # Python env (local, not committed)
  node_modules/
  dist/                     # production frontend build
```

Project folders are configurable at create time. **Archive** hides a project in the UI but keeps files. **Delete** removes DB rows and attempts to delete folders.

---

## LLM setup

Supported providers (configure in the app):

- **Self-hosted** — e.g. [Ollama](https://ollama.com) at `http://localhost:11434`
- **OpenAI-compatible** — OpenAI and compatible APIs
- **Gemini**, **Grok**

Set one connection as **primary** for research. Cloud providers need API keys; local models typically do not.

For Ollama, pull a model first (`ollama pull llama3.1:8b` or your choice) and set **context window** high enough for library Ask/suggest (8192+ for larger libraries).

---

## Updating

```bash
git pull
npm run setup    # refreshes pip + npm if dependencies changed
npm run start    # or dev:all for development
```

Your SQLite database and project folders are preserved across updates.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Run npm run setup first` | Virtualenv missing — run setup |
| UI blank / API errors in dev | Ensure API is running on 8000 and `VITE_API_BASE_URL` matches |
| `Could not reach the API` | Start backend: `npm run api` or `npm run start` |
| Port in use | Change `RESEARCH_TOOL_PORT` or stop the other process |
| LOC library slow | Live Chronicling America runs throttle ~3s per request; normal for large `max_results` |
| Stuck library run | Use **Cancel** on the library list or delete the run |

Health check: `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`

---

## Security

- Intended for **local or trusted network** use. Do not expose to the public internet without authentication and HTTPS.
- API keys live in **local SQLite** today. Treat `data/research_tool.sqlite` as sensitive.
- Binding to `0.0.0.0` allows other devices on your LAN to connect — only do this on networks you trust.

---

## Reproducibility notes

- Python packages are pinned in `requirements.txt`.
- Node versions are locked in `package-lock.json` (commit this file).
- Use `npm run setup` on a fresh clone for a consistent environment.
- Python patch version may differ across machines; 3.10+ is required, 3.11–3.12 recommended.

---

## Next steps

- [README](../README.md) — product overview and workflow
- [BACKLOG.md](../BACKLOG.md) — known limits and roadmap
