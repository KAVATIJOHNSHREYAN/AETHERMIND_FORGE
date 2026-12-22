# Aethermind Forge v1.0.0

**Enterprise GitHub Engineering Intelligence Platform** built with **FastAPI**, **Jinja2**, **HTMX**, **Alpine.js**, **Tailwind CSS**, **SQLAlchemy**, **Alembic**, **PostgreSQL**, **Redis**, and **Docker**.

## Key Capabilities
- **Authentication & GitHub OAuth**: Bcrypt password hashing, HTTP-only JWT cookies, encrypted GitHub OAuth tokens, and repository synchronization.
- **Managed Workspaces & File Indexing**: Isolated server-side Git clones, branch switching, and high-performance directory scanning.
- **Static Analysis & Architecture Discovery**: Python AST complexity/maintainability metrics, circular dependency detection, and Mermaid.js architecture & ER diagrams.
- **Security & API Intelligence**: Secret/dependency scanning, REST/WebSocket/GraphQL discovery, and safe endpoint testing.
- **AI Engineering Suite**: Grounded AI Assistant, Copilot, Documentation/README Generator, Refactoring Planner, PR Diff Review, and Semantic Code Search.
- **Enterprise Operations**: Multi-pillar Engineering Health Score, Executive Reporting, Team RBAC, Background Jobs, Plugin Framework, Multi-AI Provider Studio, Automation Workflows, Integration Hub, and Admin Governance Console.

## Quick Start
```bash
# Local (SQLite fallback)
uvicorn app.main:app --reload

# Docker (FastAPI + PostgreSQL + Redis)
docker compose up --build
```
