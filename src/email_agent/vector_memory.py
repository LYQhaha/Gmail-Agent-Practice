from __future__ import annotations

import os
from pathlib import Path

from .models import Email


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class EmailMemory:
    """Tiny RAG layer: save emails, then retrieve similar old context."""

    def __init__(self) -> None:
        self.vector_dir = _project_path(os.getenv("EMAIL_AGENT_VECTOR_DIR", ".vector_db"))
        self.embedding_model = os.getenv(
            "EMAIL_AGENT_EMBEDDING_MODEL", "text-embedding-3-small"
        )
        self.enabled = _memory_enabled()
        self._store = None

    def add(self, emails: list[Email], *, strict: bool = False) -> int:
        if not self.enabled or not emails:
            return 0
        try:
            store = self._get_store()
            texts = [email.as_text() for email in emails]
            ids = [email.id for email in emails]
            metadatas = [
                {
                    "email_id": email.id,
                    "sender": email.sender,
                    "subject": email.subject,
                    "date": email.date,
                }
                for email in emails
            ]
            store.add_texts(texts=texts, ids=ids, metadatas=metadatas)
            return len(texts)
        except Exception as exc:
            if strict:
                raise RuntimeError(f"Vector memory add failed: {exc}") from exc
            return 0

    def search(self, question: str, k: int = 3, *, strict: bool = False) -> list[str]:
        if not self.enabled or not question:
            return []
        try:
            store = self._get_store()
            return [doc.page_content for doc in store.similarity_search(question, k=k)]
        except Exception:
            if strict:
                raise
            return []

    def _get_store(self):
        if self._store is None:
            from langchain_chroma import Chroma
            from langchain_openai import OpenAIEmbeddings

            Path(self.vector_dir).mkdir(parents=True, exist_ok=True)
            embeddings = OpenAIEmbeddings(model=self.embedding_model)
            self._store = Chroma(
                collection_name="email_agent_memory",
                embedding_function=embeddings,
                persist_directory=self.vector_dir,
            )
        return self._store


def _project_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str(PROJECT_ROOT / path)


def _memory_enabled() -> bool:
    flag = os.getenv("EMAIL_AGENT_USE_MEMORY", "false").strip().lower()
    return flag in {"1", "true", "yes", "on"} and bool(os.getenv("OPENAI_API_KEY"))
