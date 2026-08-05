# InConcordance

**Research in concordance with your sources.**

InConcordance is a local-first research workspace for historians, journalists, and nonfiction writers working from digitized archives — especially [Chronicling America](https://www.loc.gov/collections/chronicling-america/) newspapers. Search a library, verify AI-suggested passages against OCR and scans, pin quotes, run grounded **Ask AI**, and export Chicago / MLA / APA citation packets to your project folder.

**Self-host:** free, runs on your machine. **Website (planned):** [inconcordance.app](https://inconcordance.app)

---

## Quick start (self-host)

**Requirements:** Node.js 18+, Python 3.10+, npm

```bash
git clone <repository-url>
cd ResearchTool
npm run setup
npm run start
```

Open **http://127.0.0.1:8000**, configure an LLM, then create a project.

Full install, configuration, LAN access, and troubleshooting: **[docs/self-host.md](./docs/self-host.md)**

---

## Run modes

| Command | Use case |
|---------|----------|
| `npm run setup` | First-time install (venv, dependencies, `.env`) |
| `npm run start` | **Production** — build UI + serve API and app on port 8000 |
| `npm run dev:all` | **Development** — hot reload (UI :5173, API :8000) |
| `npm run api` | Backend only |
| `npm run build` | Build frontend to `dist/` |

---

## Workflow

1. **LLM** — Connect self-hosted (Ollama), OpenAI-compatible, Gemini, or Grok; pick a primary model.
2. **Research (Explore)** — Ask exploratory questions before searching archives; refine dates and library prompts.
3. **Project** — Choose a folder on disk for libraries and exports. Archive or delete when done.
4. **Library** — Run a research prompt against LOC (live) or offline sample data.
5. **Review** — Suggest passages, verify against scans, pin to Notebook.
6. **Ask AI** (in workspace) — Grounded Q&A over your downloaded library with numbered sources and footnotes.
7. **Export** — Markdown + JSON to `{project}/exports/`.

---

## Stack

- Vue 3 + Vite frontend
- FastAPI + SQLite backend
- Optional local or cloud LLM providers

---

## Documentation

| Doc | Contents |
|-----|----------|
| [docs/self-host.md](./docs/self-host.md) | Install, `.env`, updates, troubleshooting |
| [BACKLOG.md](./BACKLOG.md) | Known limits and QA checklist |

---

## Data & privacy

Projects, libraries, and exports live in **folders you control**. Metadata and LLM keys are stored in `data/research_tool.sqlite` locally. This MVP is designed for single-user local use — not hardened for public internet exposure without additional auth and TLS.

---

## License

See repository license file (add if not yet present).
