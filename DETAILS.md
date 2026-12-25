# Aethermind Forge — Engineering Score & Intelligence Pipeline Details

This document explains **exactly how every score and metric is calculated** inside Aethermind Forge, along with the end-to-end analysis flowcharts.

---

## 1. End-to-End Analysis & Scoring Flowchart

When you click **Compute Score** on any repository workspace, Aethermind Forge automatically runs any missing analyzers before computing the 9-pillar Engineering Health Score:

```mermaid
flowchart TD
    A["User Opens Repository Workspace"] --> B["Git Clone into Isolated Workspace"]
    B --> C{"Click Compute Score"}
    C --> D["1. File Scanner<br/>(ScannerService)"]
    D --> E["2. Static Code Analyzer<br/>(StaticAnalysisService)"]
    D --> F["3. Architecture Discovery<br/>(ArchitectureService)"]
    D --> G["4. Security & Dependency Scanner<br/>(SecurityIntelService)"]
    E --> H["HealthScoreService.compute_snapshot()"]
    F --> H
    G --> H
    H --> I["Calculate 9 Independent Pillar Scores (0-100)"]
    I --> J["Overall Engineering Score = Average of 9 Pillars"]
    J --> K["Store EngineeringHealthSnapshot in Database"]
    K --> L["Render Dashboard, Explanations & Recommendations"]
```

---

## 2. How Every Number Is Calculated (9-Pillar Formula)

All calculations live in `app/services/health_score_service.py` (`HealthScoreService.compute_snapshot`). Every pillar is scored from **0.0 to 100.0** deterministically from the actual cloned repository files.

### Overall Engineering Score

$$\text{Overall Score} = \text{round}\left(\frac{P_1 + P_2 + P_3 + P_4 + P_5 + P_6 + P_7 + P_8 + P_9}{9},\; 1\right)$$

---

### Pillar 1: Architecture (`architecture_score`)
- **Source**: `ArchitectureService.discover_architecture(workspace)`
- **How it works**: Detects architectural patterns (Clean Architecture, MVC, Layered, Microservices, Frontend/Static, Monolithic) and scans import graphs for circular dependencies.
- **Formula**:
  $$\text{Architecture Score} = \max\bigl(0.0,\; \text{confidence\_score} - (\text{circular\_deps\_count} \times 10.0)\bigr)$$

---

### Pillar 2: Maintainability (`maintainability_score`)
- **Source**: `StaticAnalysisService.analyze_workspace(workspace)`
- **How it works**: Parses every indexed source file to measure lines of code, function/class counts, cyclomatic complexity, and docstring coverage, producing a Maintainability Index (0–100).
- **Formula**:
  $$\text{Maintainability Score} = \text{round}(\text{analysis.maintainability\_index},\; 1)$$

---

### Pillar 3: Complexity (`complexity_score`)
- **Source**: `StaticAnalysisService.analyze_workspace(workspace)`
- **How it works**: Uses the average cyclomatic complexity (`avg_complexity`) across all analyzed source files. Lower complexity yields a higher score.
- **Formula**:
  $$\text{Complexity Score} = \text{clamp}\bigl(10.0,\; 100.0,\; 100.0 - \max(0.0,\; \text{avg\_complexity} - 3.0) \times 4.5\bigr)$$

---

### Pillar 4: Documentation (`documentation_score`)
- **Source**: Static analysis docstring coverage (`doc_coverage_pct`) + presence of `README.md` or generated AI Documentation.
- **Formula**:
  $$\text{README Bonus} = \begin{cases} 30.0 & \text{if } \texttt{README.md} \text{ exists or AI Docs generated} \\ 0.0 & \text{otherwise} \end{cases}$$
  $$\text{Documentation Score} = \min\bigl(100.0,\; \text{doc\_coverage\_pct} \times 0.7 + \text{README Bonus}\bigr)$$

---

### Pillar 5: Dependencies (`dependency_score`)
- **Source**: `SecurityIntelService.scan_workspace(workspace)` (inspects `requirements.txt`, `pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`, `pom.xml`, etc.).
- **Formula**:
  - If dependencies are found:
    $$\text{Dependencies Score} = \max\bigl(40.0,\; 100.0 - (\text{medium\_severity\_count} \times 5.0)\bigr)$$
  - If the repository has no external package manifests (e.g., pure HTML/CSS/JS): `80.0`

---

### Pillar 6: Security (`security_score`)
- **Source**: `SecurityIntelService.scan_workspace(workspace)`
- **How it works**: Scans source files for exposed secrets, hardcoded API keys, insecure HTTP URLs, dangerous functions (`eval`, `exec`, `shell=True`), and vulnerable patterns, categorized by Critical / High / Medium / Low severity.
- **Formula**:
  $$\text{Security Score} = \text{round}(\text{latest\_sec.security\_score},\; 1)$$
  *(Starts at 100 and deducts points per Critical, High, Medium, and Low finding.)*

---

### Pillar 7: Organization (`organization_score`)
- **Source**: Indexed folder hierarchy (`FileIndexRepository`).
- **How it works**: Counts distinct top-level modules/directories (`top_dirs`) to measure project modularity.
- **Formula**:
  $$\text{Organization Score} = \min\bigl(100.0,\; 50.0 + (\text{len(top\_dirs)} \times 10.0)\bigr)$$

---

### Pillar 8: Testing (`testing_score`)
- **Source**: Indexed file paths containing `test` or `spec`.
- **Formula**:
  - If at least 1 test/spec file exists:
    $$\text{Testing Score} = \min\bigl(100.0,\; 30.0 + (\text{test\_files\_count} \times 15.0)\bigr)$$
  - If 0 test/spec files exist: `20.0`

---

### Pillar 9: Configuration (`config_score`)
- **Source**: Presence of recognized configuration and build manifests:
  `.env.example`, `.gitignore`, `Dockerfile`, `docker-compose.yml`, `render.yaml`, `requirements.txt`, `pyproject.toml`, `package.json`, `tsconfig.json`, `vite.config.js`, `vite.config.ts`, `next.config.js`, `next.config.mjs`, `index.html`.
- **Formula**:
  $$\text{Configuration Score} = \min\bigl(100.0,\; 25.0 + (\text{cfg\_signals\_count} \times 15.0)\bigr)$$

---

## 3. Platform Architecture Flowchart

```mermaid
flowchart LR
    subgraph Client["Frontend (Dark / Light Glassmorphism UI)"]
        UI["Jinja2 + Tailwind CSS + Alpine.js + HTMX"]
        CMD["Ctrl+K Command Palette & Mermaid Diagrams"]
    end

    subgraph Backend["FastAPI Application (app/main.py)"]
        AUTH["Auth & GitHub OAuth<br/>(JWT HTTP-Only Cookies + Fernet)"]
        WS["Workspace & Git Engine<br/>(Isolated Clones + Branching)"]
        INTEL["Intelligence Engines<br/>(Scanner, Static, Arch, Security, API, DB)"]
        AI["Multi-AI Provider & Offline Model<br/>(Copilot, Docs, Refactoring, PR Review)"]
        EXT["Enterprise Ops<br/>(Real PyPI Plugins, Teams, Jobs, Automation)"]
    end

    subgraph Storage["Persistence Layer"]
        DB[("SQLite / PostgreSQL<br/>(SQLAlchemy + Alembic)")]
        FS[("Local Workspaces<br/>(./workspaces/)")]
    end

    UI --> AUTH
    UI --> WS
    UI --> INTEL
    UI --> AI
    UI --> EXT
    AUTH --> DB
    WS --> FS
    WS --> DB
    INTEL --> FS
    INTEL --> DB
    AI --> DB
    EXT --> DB
```

---

## 4. GitHub OAuth & Repository Sync Flow

```mermaid
sequenceDiagram
    participant U as User Browser
    participant A as Aethermind Forge
    participant G as GitHub OAuth & API

    U->>A: Click "Connect GitHub"
    A->>A: Create signed JWT state token (bound to user_id)
    A->>U: Redirect to github.com/login/oauth/authorize
    U->>G: Authorize App
    G->>A: Callback /auth/github/callback?code=...&state=...
    A->>A: Verify signed state token
    A->>G: Exchange code for access_token
    A->>A: Encrypt access_token with Fernet & store in DB
    A->>G: Fetch /user/repos
    A->>U: Redirect to /repositories with synced cards
```
