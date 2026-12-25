"""100% Offline, API-Key-Less Intelligent Guide Assistant for Aethermind Forge.

Answers onboarding, technical, skeptical, troubleshooting, and verification
questions using fuzzy keyword + intent scoring with zero external API calls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class KnowledgeEntry:
    id: str
    category: str
    question: str
    keywords: tuple[str, ...]
    answer: str
    actions: tuple[tuple[str, str], ...] = field(default_factory=tuple)


KNOWLEDGE_BASE: tuple[KnowledgeEntry, ...] = (
    KnowledgeEntry(
        id="what_is",
        category="Getting Started",
        question="What is Aethermind Forge and what does it actually do?",
        keywords=("what", "about", "purpose", "project", "aethermind", "forge", "overview", "explain", "do"),
        answer=(
            "Aethermind Forge is an enterprise AI Software Engineering Intelligence Platform. "
            "It connects to your GitHub repositories, clones them into isolated server workspaces, "
            "scans every file, calculates a real 9-pillar Engineering Health Score, generates Mermaid.js "
            "architecture & database ER diagrams, detects security risks, and provides an offline + online AI Copilot."
        ),
        actions=(("Try Live Demo", "/demo"), ("Open Repositories", "/repositories")),
    ),
    KnowledgeEntry(
        id="how_to_start",
        category="Getting Started",
        question="I am a new user — what are the exact steps to use this platform?",
        keywords=("start", "begin", "new", "first", "step", "guide", "use", "how", "tutorial", "onboard"),
        answer=(
            "Follow these 4 simple steps:\n"
            "1. Click 'Try Live Demo' on the Home page (no sign-up) OR Register an account at /register.\n"
            "2. Go to Repositories (/repositories) and click 'Connect GitHub' (or paste any public GitHub repo URL).\n"
            "3. Click any repository card to clone & index it into an isolated Workspace.\n"
            "4. Click 'Compute Score' to run real File, Static, Architecture, and Security analysis and view your 9-pillar Radar Chart."
        ),
        actions=(("Try Live Demo", "/demo"), ("Repositories", "/repositories"), ("Create Account", "/register")),
    ),
    KnowledgeEntry(
        id="run_locally",
        category="Setup & Verification",
        question="How do I run Aethermind Forge locally on my computer?",
        keywords=("run", "local", "localhost", "install", "setup", "uvicorn", "python", "venv", "start", "terminal"),
        answer=(
            "To run locally without Docker:\n"
            "1. git clone https://github.com/KAVATIJOHNSHREYAN/AETHERMIND_FORGE.git\n"
            "2. python -m venv .venv && .venv\\Scripts\\activate (Windows) or source .venv/bin/activate (Mac/Linux)\n"
            "3. pip install -r requirements.txt\n"
            "4. alembic upgrade head\n"
            "5. uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app\n"
            "Then open http://localhost:8000 in your browser."
        ),
        actions=(("Check API Health", "/api/v1/health"), ("Open Swagger Docs", "/docs")),
    ),
    KnowledgeEntry(
        id="verify_works",
        category="Setup & Verification",
        question="How can I verify that everything in this project actually works and isn't fake?",
        keywords=("verify", "fake", "dummy", "real", "proof", "test", "pytest", "check", "honest", "legit", "trust", "crooked"),
        answer=(
            "You can verify every claim yourself in 30 seconds:\n"
            "1. Hit /api/v1/health to verify live database connectivity.\n"
            "2. Click /demo to watch real files get scanned and scored in real time.\n"
            "3. Import ANY public GitHub repo URL on /repositories and click 'Compute Score' — the numbers change deterministically based on actual files, AST complexity, manifests, and security findings.\n"
            "4. Run 'pytest tests/test_app.py -q' (27 automated tests) or check the green GitHub Actions CI badge on GitHub."
        ),
        actions=(("Live Health API", "/api/v1/health"), ("Try Live Demo", "/demo"), ("Swagger API Docs", "/docs")),
    ),
    KnowledgeEntry(
        id="connect_github",
        category="GitHub & OAuth",
        question="How do I connect GitHub or switch to a different GitHub account?",
        keywords=("github", "oauth", "connect", "switch", "account", "sync", "repo", "repository", "redirect", "callback"),
        answer=(
            "Go to /repositories and click 'Connect GitHub'. Your OAuth token is encrypted with Fernet before being saved.\n"
            "To switch to another GitHub account:\n"
            "1. Click 'Disconnect' in /settings (or on /repositories).\n"
            "2. Log into your other GitHub account in your browser.\n"
            "3. Click 'Connect GitHub' again — old repos are cleared and the new account's repos sync automatically."
        ),
        actions=(("Open Repositories", "/repositories"), ("GitHub Settings", "/settings")),
    ),
    KnowledgeEntry(
        id="score_calculation",
        category="Scoring & Analytics",
        question="How is the Engineering Health Score calculated? Why did my repo get a specific number?",
        keywords=("score", "health", "calculate", "formula", "math", "pillar", "radar", "low", "40", "complexity", "number"),
        answer=(
            "The Overall Engineering Score is the deterministic average of 9 independent pillars (each 0–100): "
            "Architecture, Maintainability, Complexity, Documentation, Dependencies, Security, Organization, Testing, and Configuration. "
            "When you click 'Compute Score', the platform auto-runs File Scanning, Static Analysis, Architecture Discovery, and Security Scanning. "
            "Every pillar displays its exact reason under 'Score Explanations' (and full math formulas are in DETAILS.md)."
        ),
        actions=(("DORA Analytics", "/analytics"), ("Workspaces", "/workspaces")),
    ),
    KnowledgeEntry(
        id="offline_ai",
        category="AI & Privacy",
        question="Does the AI work without an API key or internet? How does Offline AI work?",
        keywords=("offline", "api", "key", "openai", "gemini", "claude", "ollama", "internet", "free", "cost", "llm", "copilot"),
        answer=(
            "Yes! Aethermind Forge includes a built-in 'Aethermind-Offline' engine AND this offline 3D Guide Assistant — both work with ZERO API keys and ZERO internet. "
            "For repository Copilot questions, it reads your actual indexed files, architecture report, and security findings locally. "
            "If you want cloud LLMs (OpenAI, OpenRouter, Anthropic, or local Ollama), you can add them anytime in /ai-studio."
        ),
        actions=(("Open AI Studio", "/ai-studio"),),
    ),
    KnowledgeEntry(
        id="code_safety",
        category="AI & Privacy",
        question="Does Aethermind Forge modify, execute, or steal my source code?",
        keywords=("safe", "safety", "security", "steal", "modify", "execute", "hack", "private", "encrypt", "password", "token"),
        answer=(
            "Never. All scanners and analyzers are 100% static — your repository code is NEVER executed. "
            "Files are never modified unless you explicitly edit a file in the Code Viewer and confirm pushing to GitHub. "
            "Passwords are hashed with bcrypt, sessions use HttpOnly JWT cookies, and GitHub tokens are encrypted at rest with Fernet."
        ),
        actions=(("Security Center", "/security-center"), ("Settings", "/settings")),
    ),
    KnowledgeEntry(
        id="dora_analytics",
        category="Scoring & Analytics",
        question="What does DORA Analytics mean?",
        keywords=("dora", "analytics", "metrics", "deployment", "lead", "mttr", "failure", "compare"),
        answer=(
            "DORA stands for DevOps Research and Assessment (Google Cloud). It tracks 4 elite engineering metrics: "
            "Deployment Frequency, Lead Time for Changes, Change Failure Rate, and Mean Time to Recovery (MTTR). "
            "In Aethermind Forge, /analytics lets you compare Engineering Health Scores across all your repositories side by side."
        ),
        actions=(("Open DORA Analytics", "/analytics"),),
    ),
    KnowledgeEntry(
        id="background_jobs",
        category="Enterprise Features",
        question="What is the Background Jobs & Queue page for?",
        keywords=("job", "jobs", "queue", "background", "celery", "redis", "async", "empty", "worker"),
        answer=(
            "Background Jobs & Queue (/jobs) tracks heavy asynchronous operations (cloning, scanning, automation workflows, and report exports) "
            "so the UI stays fast. It shows Task name, Status, Retry count, and Summary. It starts empty until you trigger an automation or queued job."
        ),
        actions=(("Background Jobs", "/jobs"), ("Automation", "/automation")),
    ),
    KnowledgeEntry(
        id="plugins",
        category="Enterprise Features",
        question="Are the plugins real installations or dummy placeholders?",
        keywords=("plugin", "plugins", "pip", "pypi", "install", "extension", "sdk", "marketplace"),
        answer=(
            "They are REAL installations! Clicking Install on /plugins runs an actual Python 'pip install' for the package "
            "(and supports installing any custom PyPI package by name) while recording its status in the database."
        ),
        actions=(("Plugin Marketplace", "/plugins"),),
    ),
    KnowledgeEntry(
        id="share_badge",
        category="Portfolio & Sharing",
        question="How do I share my repository score on my resume or GitHub README?",
        keywords=("share", "public", "link", "badge", "svg", "resume", "portfolio", "readme", "export", "pdf"),
        answer=(
            "You have 3 ways to showcase your work:\n"
            "1. Click 'Share Public Report' on any Health Dashboard to get a 30-day read-only link (/share/{token}).\n"
            "2. Embed a live SVG score badge in your GitHub README using /api/v1/badge/{workspace_id}.svg.\n"
            "3. Export full reports in JSON, Markdown, HTML, or PDF."
        ),
        actions=(("Workspaces", "/workspaces"),),
    ),
    KnowledgeEntry(
        id="webhooks",
        category="GitHub & OAuth",
        question="How do I set up automatic re-scanning when I push to GitHub?",
        keywords=("webhook", "auto", "rescan", "push", "ci", "cd", "actions", "trigger"),
        answer=(
            "Go to /settings and copy your Webhook URL (https://<your-host>/api/v1/webhooks/github). "
            "In your GitHub repo, open Settings -> Webhooks -> Add webhook, paste the URL, set Content-Type to application/json, and save. "
            "Every git push will automatically sync, re-scan, and update your Health Score!"
        ),
        actions=(("Copy Webhook URL", "/settings"),),
    ),
    KnowledgeEntry(
        id="deploy_render",
        category="Deployment & Cloud",
        question="How is this deployed on Render and how do I keep my database permanent for free?",
        keywords=("render", "deploy", "cloud", "docker", "postgres", "postgresql", "neon", "supabase", "sqlite", "reset", "sleep"),
        answer=(
            "Aethermind Forge deploys on Render in one click via render.yaml + Dockerfile. "
            "Because Render's free tier uses ephemeral SQLite by default, you can make your data 100% permanent for free by creating a free PostgreSQL DB "
            "at neon.tech or supabase.com and pasting its connection URL into Render's DATABASE_URL environment variable."
        ),
        actions=(("Runtime Diagnostics", "/settings"),),
    ),
    KnowledgeEntry(
        id="theme_profile_notes",
        category="UI & Account",
        question="How do I switch Dark/Light theme, use Ctrl+K, or save personal notes?",
        keywords=("theme", "dark", "light", "mode", "notes", "profile", "shortcut", "ctrl", "command", "palette"),
        answer=(
            "- Theme: Click the Sun/Moon icon in the top navbar or use the Dark/Light buttons in /settings.\n"
            "- Command Palette: Press Ctrl + K (or Cmd + K) anywhere to jump to any page instantly.\n"
            "- Personal Notes: Open /profile to view your live repo/workspace stats and save personal engineering notes."
        ),
        actions=(("Open Profile", "/profile"), ("Open Settings", "/settings")),
    ),
)


class GuideAssistantService:
    """Offline fuzzy-matching Q&A engine for the 3D AETHER-BOT Guide Assistant."""

    @staticmethod
    def list_faqs() -> list[dict]:
        """Return all structured FAQs grouped-ready for the /faq page."""
        return [
            {
                "id": entry.id,
                "category": entry.category,
                "question": entry.question,
                "answer": entry.answer,
                "actions": [{"label": lbl, "url": url} for lbl, url in entry.actions],
            }
            for entry in KNOWLEDGE_BASE
        ]

    @staticmethod
    def ask(question: str) -> dict:
        """Match any user query (including informal/crooked phrasing) to the best offline answer."""
        cleaned = re.sub(r"[^a-z0-9\s]", " ", (question or "").lower()).strip()
        tokens = set(cleaned.split())
        if not tokens:
            return {
                "answer": "Ask me anything about Aethermind Forge — how to run it, connect GitHub, verify scores, or deploy to Render!",
                "category": "AETHER-BOT",
                "actions": [{"label": "Browse Full FAQ", "url": "/faq"}, {"label": "Try Live Demo", "url": "/demo"}],
                "confidence": 1.0,
            }

        best_entry: KnowledgeEntry | None = None
        best_score = 0.0

        for entry in KNOWLEDGE_BASE:
            score = 0.0
            q_tokens = set(re.sub(r"[^a-z0-9\s]", " ", entry.question.lower()).split())
            for kw in entry.keywords:
                if kw in tokens:
                    score += 3.0
                elif any(kw in t or t in kw for t in tokens if len(t) >= 3):
                    score += 1.5
            overlap = tokens & q_tokens
            score += len(overlap) * 0.6

            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_score >= 1.5:
            confidence = min(0.99, round(0.65 + best_score * 0.05, 2))
            return {
                "answer": best_entry.answer,
                "category": best_entry.category,
                "actions": [{"label": lbl, "url": url} for lbl, url in best_entry.actions],
                "confidence": confidence,
            }

        return {
            "answer": (
                "I'm AETHER-BOT (100% Offline Guide — no API key needed). I didn't find an exact match for that phrasing, "
                "but I can help you with:\n"
                "• Running locally or deploying to Render\n"
                "• Connecting or switching GitHub accounts\n"
                "• Verifying real 9-pillar Engineering Health Scores\n"
                "• Using Offline AI, Webhooks, Plugins, DORA Analytics, or Public Share Links.\n"
                "Try asking one of those or open the full FAQ page!"
            ),
            "category": "General Guidance",
            "actions": [
                {"label": "Open Full FAQ", "url": "/faq"},
                {"label": "Try Live Demo", "url": "/demo"},
                {"label": "Open Settings", "url": "/settings"},
            ],
            "confidence": 0.6,
        }
