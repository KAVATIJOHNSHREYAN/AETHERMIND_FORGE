from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.phase22_24 import AIProviderConfig, PromptTemplate


class AIProviderService:
    """Unified Multi-AI Provider & Prompt Studio management."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add_provider(
        self, provider_name: str, model_name: str, base_url: str | None = None, temperature: float = 0.2
    ) -> AIProviderConfig:
        cfg = AIProviderConfig(
            provider_name=provider_name.strip(),
            model_name=model_name.strip(),
            base_url=base_url.strip() if base_url else None,
            temperature=temperature,
        )
        self.db.add(cfg)
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    def list_providers(self) -> list[AIProviderConfig]:
        providers = list(self.db.scalars(select(AIProviderConfig).order_by(AIProviderConfig.priority.asc())).all())
        if not any(p.provider_name.lower() == "aethermind-offline" for p in providers):
            offline = AIProviderConfig(
                provider_name="Aethermind-Offline",
                model_name="local-grounded-v1",
                base_url="local://offline",
                temperature=0.0,
                is_active=True,
                priority=0,
            )
            self.db.add(offline)
            self.db.commit()
            self.db.refresh(offline)
            providers.insert(0, offline)
        return providers

    def save_prompt(self, slug: str, system_prompt: str) -> PromptTemplate:
        max_ver = self.db.scalar(
            select(func.coalesce(func.max(PromptTemplate.version_number), 0)).where(
                PromptTemplate.slug == slug.strip()
            )
        ) or 0
        pt = PromptTemplate(
            slug=slug.strip(),
            version_number=max_ver + 1,
            system_prompt=system_prompt.strip(),
        )
        self.db.add(pt)
        self.db.commit()
        self.db.refresh(pt)
        return pt

    def list_prompts(self) -> list[PromptTemplate]:
        return list(
            self.db.scalars(
                select(PromptTemplate).order_by(PromptTemplate.created_at.desc()).limit(30)
            ).all()
        )

    def test_provider_live(self, provider_id: int, api_key: str, prompt: str) -> str:
        """Perform a real HTTP call to the configured OpenAI-compatible or Ollama provider."""
        import httpx

        cfg = self.db.get(AIProviderConfig, provider_id)
        if not cfg:
            return "Provider not found."

        if cfg.provider_name.lower() == "aethermind-offline" or (cfg.base_url or "").startswith("local://"):
            from app.services.ops_service import OpsService
            m = OpsService(self.db).get_system_metrics()
            return (
                f"[Offline Local Model: {cfg.model_name}] Ready with zero internet! "
                f"Prompt received: '{prompt.strip() or 'Hello'}'. "
                f"Live local context: {m['total_repositories']} repositories, "
                f"{m['total_workspaces']} workspaces, DB={m['database_status']}."
            )

        default_urls = {
            "openai": "https://api.openai.com/v1",
            "openrouter": "https://openrouter.ai/api/v1",
            "ollama": "http://localhost:11434/v1",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
        }
        base = (cfg.base_url or default_urls.get(cfg.provider_name.lower(), "http://localhost:11434/v1")).rstrip("/")
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    url,
                    headers=headers,
                    json={
                        "model": cfg.model_name,
                        "messages": [{"role": "user", "content": prompt.strip() or "Say hello in one sentence."}],
                        "temperature": cfg.temperature,
                    },
                )
            if resp.status_code != 200:
                return f"HTTP {resp.status_code} from {url}: {resp.text[:300]}"
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception as exc:
            return f"Connection error to {url}: {exc}"
