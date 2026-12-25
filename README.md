# Aethermind Forge

[![CI — Aethermind Forge](https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE/actions/workflows/ci.yml/badge.svg)](https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Enterprise-Grade AI Software Engineering Intelligence Platform** — built from the ground up across **30 full-stack engineering phases** using **Python FastAPI, SQLAlchemy, Alembic, Jinja2, HTMX, Tailwind CSS, Alpine.js, Chart.js, and Mermaid.js**.

- **Live Production App**: [https://aethermind-forge.onrender.com](https://aethermind-forge.onrender.com)
- **One-Click Live Demo (No Sign-Up)**: [https://aethermind-forge.onrender.com/demo](https://aethermind-forge.onrender.com/demo)
- **Scoring Formulas & Flowcharts**: [DETAILS.md](./DETAILS.md)

---

## What Is Aethermind Forge?

Modern software teams juggle dozens of disconnected tools to understand code quality, architecture, security vulnerabilities, API surfaces, database schemas, and engineering health.

**Aethermind Forge** unifies all of this into a single, self-hostable **GitHub Engineering Intelligence Platform**:
1. **Connect** any GitHub account via OAuth (or import any public repository URL directly).
2. **Clone & Index** repositories into isolated server-side workspaces without modifying source code.
3. **Analyze** every file for static complexity, architecture patterns, security risks, API endpoints, and database models.
4. **Score & Visualize** repository maturity using a deterministic **9-Pillar Engineering Health Score**, interactive **Chart.js Radar & Trend graphs**, and **Mermaid.js Architecture & ER Diagrams**.
5. **Reason with AI** using a repository-grounded **AI Engineering Copilot (with live SSE streaming)**, **Offline Local Model**, **PR Diff Reviewer**, **Refactoring Planner**, and **Versioned Documentation / PDF Generator**.

---

## Point-Wise Feature Breakdown

### 1. Authentication, Security & GitHub Integration
- **Secure User Accounts**: Bcrypt password hashing (72-byte safe), HTTP-only JWT session cookies, role-based access control (RBAC), and protected routes.
- **GitHub OAuth & Account Switching**: Host-safe signed JWT OAuth `state` tokens, Fernet-encrypted GitHub access tokens at rest, multi-account disconnect/switch support, and public repository URL import.
- **One-Click Live Demo Mode (`/demo`)**: Instant guest reviewer experience with a pre-loaded, fully analyzed FastAPI microservice workspace — zero registration required.
- **GitHub Webhook Auto-Rescan (`/api/v1/webhooks/github`)**: Optional HMAC-SHA256 signature verification that automatically pulls, re-scans, and recomputes Health Scores on every `git push`.

### 2. Managed Workspaces & Project Indexing
- **Isolated Git Workspaces**: Clones repositories into isolated server directories, tracks branch/commit metadata, prevents duplicate clones, and cleans up safely.
- **High-Performance File Scanner**: Indexes folder hierarchies, file metadata, language distributions, and line counts while excluding `.git`, `node_modules`, `__pycache__`, `.venv`, and build artifacts.
- **Interactive Code Browser**: Inspect files directly in the workspace and optionally commit/push edits back to GitHub with explicit user confirmation.

### 3. Static Analysis, Architecture & Security Intelligence
- **Static Code Analysis Engine**: Calculates cyclomatic complexity, maintainability index, function/class/method counts, docstring coverage, and code quality issues without executing untrusted code.
- **Software Architecture Discovery**: Automatically detects architectural patterns (Clean Architecture, MVC, Layered, Microservices, Frontend/Static, Monolithic), flags circular dependencies, and renders interactive **Mermaid.js** diagrams.
- **Security & Dependency Intelligence**: Scans manifests (`requirements.txt`, `pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`, `pom.xml`, `composer.json`) and source code for hardcoded secrets, insecure patterns, and dependency risks categorized by Critical / High / Medium / Low severity.
- **API Discovery & Database Intelligence**: Automatically detects REST/GraphQL/WebSocket routes and ORM/SQL models, generating interactive **Entity Relationship Diagrams (ERDs)** and API collections.

### 4. Engineering Health Score & Executive Analytics
- **9-Pillar Deterministic Scoring**: Evaluates **Architecture, Maintainability, Complexity, Documentation, Dependencies, Security, Organization, Testing, and Configuration** (0–100 each) with transparent explanations and prioritized recommendations (see [DETAILS.md](./DETAILS.md)).
- **Interactive Visualizations**: Live **Chart.js 9-Pillar Radar Chart** and **Historical Score Trend Line Graph**.
- **Public Shareable Reports (`/share/{token}`) & Live SVG Score Badges (`/api/v1/badge/{workspace_id}.svg`)**: Generate 30-day signed read-only report links and live dynamic SVG badges for resumes, portfolios, or GitHub READMEs.
- **DORA Analytics & Multi-Repo Comparison**: Side-by-side repository health comparison and JSON/Markdown/HTML/PDF report exports.

### 5. AI Engineering Suite (Online + Offline)
- **AI Engineering Copilot (Live SSE Streaming)**: Token-by-token streaming responses grounded in your repository's actual files, architecture, and security findings.
- **Multi-AI Provider Studio + Built-In Offline Model**: Configure OpenAI, OpenRouter, Anthropic, Ollama, or use **`Aethermind-Offline`** with zero internet or API key required.
- **3D Holographic Offline Guide Assistant (`AETHER-BOT`)**: Floating 3D animated robotic assistant available on every page — 100% offline with zero API keys — answering onboarding, troubleshooting, and verification questions with clickable quick-action links.
- **Searchable FAQ & Verification Center (`/faq`)**: Dedicated FAQ hub with an embedded 3D AETHER-BOT console and 15+ honest, searchable technical FAQs.
- **AI Documentation & README Generator**: Generates versioned documentation with live preview and PDF/Markdown/HTML export.
- **AI Refactoring Planner, Software Architect & PR Diff Reviewer**: Generates prioritized refactoring roadmaps, system evolution plans, and pull request code reviews.

### 6. Enterprise Operations & Modern UX
- **Real PyPI Plugin Marketplace**: Install real Python packages via `pip` and manage custom extensions.
- **Team Collaboration, Background Jobs, Automation & Integration Hub**: Multi-user workspaces, async job queue tracking, visual workflow automation, operations monitoring, and Admin Console with feature flags.
- **Futuristic Glassmorphism UI**: Dark & Light theme switcher, `Ctrl + K` Command Palette, responsive mobile/desktop layout, custom SVG favicon, live Profile stats & Personal Engineering Notes, and comprehensive Platform Settings.

---

## System Architecture Flowchart

```mermaid
flowchart TD
    User(["Developer / Technical Reviewer"]):::entry --> Web["FastAPI + Jinja2 + Tailwind + Alpine.js + HTMX"]:::web
    Web --> Auth["JWT Auth + GitHub OAuth (Fernet Encrypted)"]:::auth
    Web --> Demo["One-Click Live Demo (/demo)"]:::demo
    Web --> WS["Isolated Git Workspaces"]:::git
    WS --> Scan["File Scanner & Indexer"]:::engine
    Scan --> Static["Static Code Analyzer"]:::engine
    Scan --> Arch["Architecture Discovery (Mermaid.js)"]:::engine
    Scan --> Sec["Security & Dependency Scanner"]:::security
    Scan --> APIDB["API Discovery & Database ERD Engine"]:::engine
    Static & Arch & Sec --> Health["9-Pillar Engineering Health Score + Chart.js"]:::score
    Health --> Share["Public Shareable Reports (/share/token)"]:::output
    Health --> AI["AI Copilot (SSE), Docs Generator & Refactoring Planner"]:::ai
    AI --> DB[("PostgreSQL / SQLite via SQLAlchemy + Alembic")]:::db

    classDef entry fill:#0284c7,stroke:#38bdf8,color:#ffffff,stroke-width:2px
    classDef web fill:#0369a1,stroke:#7dd3fc,color:#ffffff,stroke-width:2px
    classDef auth fill:#be123c,stroke:#fb7185,color:#ffffff,stroke-width:2px
    classDef demo fill:#d97706,stroke:#fbbf24,color:#ffffff,stroke-width:2px
    classDef git fill:#0f766e,stroke:#2dd4bf,color:#ffffff,stroke-width:2px
    classDef engine fill:#4f46e5,stroke:#818cf8,color:#ffffff,stroke-width:2px
    classDef security fill:#9f1239,stroke:#fda4af,color:#ffffff,stroke-width:2px
    classDef score fill:#059669,stroke:#34d399,color:#ffffff,stroke-width:2px
    classDef ai fill:#7c3aed,stroke:#c084fc,color:#ffffff,stroke-width:2px
    classDef output fill:#0d9488,stroke:#5eead4,color:#ffffff,stroke-width:2px
    classDef db fill:#334155,stroke:#94a3b8,color:#ffffff,stroke-width:2px
```

---

## Project Structure

```text
AETHERMIND FORGE/
├── alembic/                 # Database migrations (18+ versioned migrations)
├── app/
│   ├── core/                # Centralized Pydantic config, JWT/Bcrypt/Fernet security, dependencies
│   ├── db/                  # SQLAlchemy engine, session factory, Postgres URL normalization
│   ├── models/              # 20+ ORM models (Users, Repos, Workspaces, Analysis, AI, Ops, etc.)
│   ├── repositories/        # Data access layer
│   ├── routes/              # FastAPI routers (pages, auth, workspaces, ops, api/webhooks/SSE)
│   ├── schemas/             # Pydantic validation schemas
│   ├── services/            # Modular intelligence engines (Scanner, Static, Arch, Security, Health, AI, Plugins)
│   ├── static/              # Custom CSS (Dark/Light glassmorphism), JS, SVG favicon
│   ├── templates/           # Reusable Jinja2 layouts, partials, and 30+ dashboard pages
│   └── utils/               # Structured logging and PDF export utilities
├── tests/                   # Automated end-to-end & unit test suite (28 tests)
├── .github/workflows/ci.yml # Automated GitHub Actions CI pipeline
├── Dockerfile               # Production Docker image
├── docker-compose.yml       # Multi-container local/production stack
├── render.yaml              # One-click Render Blueprint configuration
├── DETAILS.md               # Exact 9-pillar math formulas & sequence/architecture flowcharts
└── requirements.txt         # Python dependencies
```

---

## Quick Start

### 1. Local Execution (Without Docker)
```bash
git clone https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE.git
cd AETHERMIND_FORGE

python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # macOS / Linux

pip install -r requirements.txt
cp .env.example .env

alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
```
Open **http://localhost:8000** (or **http://localhost:8000/demo** for instant guest access).

### 2. Docker Execution
```bash
docker compose up --build
```

### 3. Cloud Deployment on Render (with Free Persistent PostgreSQL)
1. Deploy via **Render Blueprint** using [render.yaml](./render.yaml) and [Dockerfile](./Dockerfile).
2. *(Optional for permanent free cloud storage)* Create a free PostgreSQL database on [neon.tech](https://neon.tech) or [supabase.com](https://supabase.com) and set `DATABASE_URL` in Render Environment — Aethermind Forge automatically normalizes `postgres://` URLs and runs `alembic upgrade head` on startup.
3. *(Optional for GitHub OAuth)* Set `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, and `GITHUB_REDIRECT_URI` (`https://<your-app>.onrender.com/auth/github/callback`).
4. *(Optional for Auto-Rescan)* Add `https://<your-app>.onrender.com/api/v1/webhooks/github` under your GitHub repo's **Settings → Webhooks** (`application/json`).

---

## Running Tests

```bash
python -m pytest tests/test_app.py -q
```

---

## License

This project is licensed under the **MIT License**.
