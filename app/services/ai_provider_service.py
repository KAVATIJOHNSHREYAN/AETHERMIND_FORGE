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
        return list(self.db.scalars(select(AIProviderConfig).order_by(AIProviderConfig.priority.asc())).all())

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
