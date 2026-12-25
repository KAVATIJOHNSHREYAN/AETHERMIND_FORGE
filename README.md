# Aethermind Forge

[![CI — Aethermind Forge](https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE/actions/workflows/ci.yml/badge.svg)](https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE/actions/workflows/ci.yml)

**AI Software Engineering Intelligence Platform** — built with Python FastAPI, SQLAlchemy, Alembic, Jinja2, HTMX, Tailwind CSS, Alpine.js, and Mermaid.js.

- **Live Deployment**: [https://aethermind-forge.onrender.com](https://aethermind-forge.onrender.com)
- **Scoring & Pipeline Details**: See [DETAILS.md](./DETAILS.md) for exact formulas and flowcharts.

---

## Architecture Overview

```mermaid
flowchart TD
    User["Developer / Engineering Lead"] --> Web["Aethermind Forge Web App (FastAPI + Jinja2 + Tailwind)"]
    Web --> OAuth["GitHub OAuth & Repo Sync"]
    Web --> Clone["Isolated Git Workspaces"]
    Clone --> Scan["File Scanner & Indexer"]
    Scan --> Static["Static Code Analysis"]
    Scan --> Arch["Architecture Discovery (Mermaid)"]
    Scan --> Sec["Security & Dependency Intelligence"]
    Scan --> API["API & Database Intelligence (ERD)"]
    Static & Arch & Sec --> Health["9-Pillar Engineering Health Score"]
    Health --> AI["AI Copilot, Docs Generator & Refactoring Planner"]
    AI --> Export["PDF / HTML / Markdown / JSON Reports"]
```

---

## Key Capabilities

- **Authentication & GitHub OAuth**: Bcrypt password hashing, HTTP-only JWT cookies, Fernet-encrypted GitHub tokens, account switching, and public repo URL import.
- **Isolated Repository Workspaces**: Clone any repository into an isolated workspace, browse files, inspect code, and optionally commit/push edits to GitHub with explicit permission.
- **Static Code Analysis & Architecture Discovery**: Cyclomatic complexity, maintainability index, docstring coverage, pattern detection, and interactive Mermaid.js architecture & dependency diagrams.
- **Security & Dependency Intelligence**: Secret scanning, vulnerability detection, and dependency health across Python, Node.js, Go, Rust, Java, and PHP manifests.
- **9-Pillar Engineering Health Score**: Deterministic scoring across Architecture, Maintainability, Complexity, Documentation, Dependencies, Security, Organization, Testing, and Configuration (see [DETAILS.md](./DETAILS.md)).
- **AI Engineering Suite**: Multi-AI Provider Studio (including a built-in **Aethermind-Offline** local model), AI Engineering Assistant, AI Copilot, AI Software Architect, PR Diff Review, and versioned README/PDF Documentation Generator.
- **Enterprise Modules**: Real PyPI Plugin Marketplace, Team RBAC & Collaboration, Background Job Queue, Automation Workflows, Integration Hub, Operations Monitoring, and Dark/Light Glassmorphism UI with `Ctrl+K` Command Palette.

---

## Quick Start (Local)

```bash
# 1. Clone the repository
git clone https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE.git
cd AETHERMIND_FORGE

# 2. Create virtual environment & install dependencies
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # macOS / Linux
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env

# 4. Run database migrations & start server
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
```

Open **http://localhost:8000** in your browser.

---

## Quick Start (Docker / Render)

```bash
docker compose up --build
```

For cloud deployment on **Render**, this repository includes [render.yaml](./render.yaml) and [Dockerfile](./Dockerfile) for one-click Blueprint deployment.

### Persistent Free Cloud Database (Neon / Supabase PostgreSQL)
Render's free tier uses ephemeral SQLite storage by default. To make your users, repositories, and scores **100% persistent forever for free**:
1. Create a free PostgreSQL database at [neon.tech](https://neon.tech) or [supabase.com](https://supabase.com) and copy the connection string (`postgresql://...`).
2. In **Render Dashboard → `aethermind-forge` → Environment**, replace `DATABASE_URL` with your Neon/Supabase URL and click **Save Changes**.
3. Aethermind Forge automatically normalizes `postgres://` URLs and runs `alembic upgrade head` on startup.

### GitHub Webhook Auto-Rescan
To automatically re-scan and recompute Engineering Health Scores on every `git push`:
1. In your GitHub repo → **Settings → Webhooks → Add webhook**:
   - **Payload URL**: `https://aethermind-forge.onrender.com/api/v1/webhooks/github`
   - **Content type**: `application/json`
   - **Secret** *(optional)*: set `GITHUB_WEBHOOK_SECRET` in Render Environment to match.

---

## Running Tests

```bash
pytest tests/test_app.py -q
```
