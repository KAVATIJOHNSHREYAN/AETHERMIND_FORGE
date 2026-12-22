from collections import Counter
import json
import math
from pathlib import Path
import re
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.phase16_18 import SemanticIndexEntry
from app.models.workspace import Workspace
from app.repositories.file_index_repository import FileIndexRepository

TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{1,}")


def _tokenize(text: str) -> Counter:
    return Counter(t.lower() for t in TOKEN_RE.findall(text))


def _cosine(c1: Counter, c2: Counter) -> float:
    if not c1 or not c2:
        return 0.0
    common = set(c1.keys()) & set(c2.keys())
    dot = sum(c1[k] * c2[k] for k in common)
    norm1 = math.sqrt(sum(v * v for v in c1.values()))
    norm2 = math.sqrt(sum(v * v for v in c2.values()))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


class SemanticSearchService:
    """Semantic code search & knowledge graph service."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.index_repo = FileIndexRepository(db)

    def build_index(self, workspace: Workspace) -> int:
        files = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        root = Path(workspace.local_path)
        entries: list[SemanticIndexEntry] = []

        for f in files:
            full_path = root / f.relative_path
            if not full_path.exists():
                continue
            try:
                content = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            combined = f"{f.relative_path} {f.language} {content[:8000]}"
            tokens = dict(_tokenize(combined).most_common(120))
            snippet = "\n".join(content.splitlines()[:12])[:600]
            entries.append(
                SemanticIndexEntry(
                    workspace_id=workspace.id,
                    relative_path=f.relative_path,
                    language=f.language,
                    snippet=snippet,
                    tokens_json=json.dumps(tokens),
                )
            )

        self.db.execute(delete(SemanticIndexEntry).where(SemanticIndexEntry.workspace_id == workspace.id))
        if entries:
            self.db.add_all(entries)
        self.db.commit()
        return len(entries)

    def search(self, workspace_id: int, query: str, limit: int = 10) -> list[dict]:
        q_tokens = _tokenize(query)
        entries = list(
            self.db.scalars(
                select(SemanticIndexEntry).where(SemanticIndexEntry.workspace_id == workspace_id)
            ).all()
        )
        scored: list[dict] = []
        for e in entries:
            e_tokens = Counter(json.loads(e.tokens_json))
            score = _cosine(q_tokens, e_tokens)
            if score > 0:
                scored.append(
                    {
                        "relative_path": e.relative_path,
                        "language": e.language,
                        "score": round(score * 100, 1),
                        "snippet": e.snippet,
                    }
                )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:limit]
