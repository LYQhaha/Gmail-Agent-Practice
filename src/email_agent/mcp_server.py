from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from .graph import build_email_agent, make_source
from .vector_memory import EmailMemory

ROOT = Path(__file__).resolve().parents[2]

load_dotenv(ROOT / ".env", override=True)


def _mirror_proxy_vars() -> None:
    for upper, lower in (
        ("HTTP_PROXY", "http_proxy"),
        ("HTTPS_PROXY", "https_proxy"),
    ):
        value = os.getenv(upper) or os.getenv(lower)
        if value:
            os.environ[upper] = value
            os.environ[lower] = value


_mirror_proxy_vars()

MCP_HOST = os.getenv("EMAIL_AGENT_MCP_HOST", "127.0.0.1")
MCP_PORT = int(os.getenv("EMAIL_AGENT_MCP_PORT", "8000"))
MCP_PATH = os.getenv("EMAIL_AGENT_MCP_PATH", "/mcp")
MCP_TRANSPORT = os.getenv("EMAIL_AGENT_MCP_TRANSPORT", "stdio")

mcp = FastMCP(
    "email-agent",
    host=MCP_HOST,
    port=MCP_PORT,
    streamable_http_path=MCP_PATH,
)


@mcp.tool()
def email_assistant(task: str, limit: int = 50) -> str:
    """Preferred natural-language entry point for email tasks.

    Use this tool when the user asks in natural language. It routes exact Gmail
    searches/counts to Gmail, semantic history questions to vector memory, and
    recent-email summaries to the email agent.
    """
    route = _route_task(task)
    if route == "exact_gmail":
        query = _gmail_query_from_task(task)
        result = search_gmail(query=query, limit=limit)
        return (
            "# Email Assistant\n\n"
            f"Task: {task}\n"
            "Route: exact Gmail search\n\n"
            f"{result}"
        )

    if route == "semantic_memory":
        sync_query = _time_query_from_task(task, default="newer_than:30d")
        search_query = _semantic_query_from_task(task)
        result = sync_and_search_email_memory(
            search_query=search_query,
            sync_query=sync_query,
            source="gmail",
            limit=limit,
            k=5,
        )
        return (
            "# Email Assistant\n\n"
            f"Task: {task}\n"
            "Route: sync and semantic vector search\n\n"
            f"{result}"
        )

    query = _time_query_from_task(task, default="newer_than:7d")
    result = check_email(query=query, source="gmail", limit=min(limit, 20))
    return (
        "# Email Assistant\n\n"
        f"Task: {task}\n"
        "Route: recent email summary\n\n"
        f"{result}"
    )


@mcp.tool()
def check_email(query: str = "newer_than:7d", source: str = "gmail", limit: int = 10) -> str:
    """Low-level summary tool. Prefer email_assistant for natural-language requests."""
    app = build_email_agent(make_source(source), memory=NoopMemory())
    result = app.invoke(
        {
            "query": query,
            "limit": limit,
            "emails": [],
            "retrieved_context": [],
            "analysis": "",
            "report": "",
            "error": "",
        }
    )
    return result["report"]


@mcp.tool()
def search_gmail(query: str = "newer_than:7d", limit: int = 20) -> str:
    """Low-level exact Gmail search. Prefer email_assistant for user requests."""
    email_source = make_source("gmail")
    emails = email_source.fetch(query=query, limit=limit)
    lines = [
        "# Gmail Search Results",
        "",
        f"Query: {query}",
        f"Fetched emails: {len(emails)}",
        f"Limit: {limit}",
        "",
        "Use this tool for exact Gmail filtering by sender, date, labels, or keywords. "
        "Use vector memory tools for semantic memory search, not exact counting.",
        "",
        "## Emails",
    ]
    if not emails:
        lines.append("- No emails found")
    for email in emails:
        lines.append(f"- [{email.date}] {email.sender}: {email.subject}")
    return "\n".join(lines)


@mcp.tool()
def sync_email_memory(
    query: str = "newer_than:30d",
    source: str = "gmail",
    limit: int = 50,
) -> str:
    """Low-level Chroma sync. Prefer email_assistant unless explicitly syncing."""
    memory = EmailMemory()
    if not memory.enabled:
        return (
            "Vector memory is disabled. Set EMAIL_AGENT_USE_MEMORY=true and "
            "OPENAI_API_KEY in .env."
        )

    email_source = make_source(source)
    emails = email_source.fetch(query=query, limit=limit)
    added = memory.add(emails, strict=True)
    return (
        "# Email Memory Sync\n\n"
        f"Query: {query}\n"
        f"Fetched emails: {len(emails)}\n"
        f"Upserted in vector DB: {added}\n"
        f"Vector DB directory: {memory.vector_dir}"
    )


@mcp.tool()
def search_email_memory(query: str, k: int = 5) -> str:
    """Low-level semantic memory search. Not for exact counts; prefer email_assistant."""
    memory = EmailMemory()
    if not memory.enabled:
        return (
            "Vector memory is disabled. Set EMAIL_AGENT_USE_MEMORY=true and "
            "OPENAI_API_KEY in .env."
        )

    results = memory.search(query, k=k, strict=True)
    if not results:
        return f"No vector memory results found for: {query}"

    sections = [f"# Email Memory Search\n\nQuery: {query}\nResults: {len(results)}"]
    sections.append(
        "Note: vector memory search is semantic and returns the closest matches. "
        "It is not an exhaustive Gmail count. Use search_gmail for exact filters."
    )
    for index, result in enumerate(results, start=1):
        sections.append(f"## Result {index}\n{result}")
    return "\n\n".join(sections)


@mcp.tool()
def memory_status() -> str:
    """Diagnostic tool for Chroma status. Use only when debugging memory setup."""
    memory = EmailMemory()
    lines = [
        "# Email Memory Status",
        f"Enabled: {memory.enabled}",
        f"Vector DB directory: {memory.vector_dir}",
        f"Embedding model: {memory.embedding_model}",
    ]
    try:
        store = memory._get_store()
        count = store._collection.count()
        lines.append("Chroma initialization: OK")
        lines.append(f"Stored documents: {count}")
    except Exception as exc:
        lines.append("Chroma initialization: FAILED")
        lines.append(f"Reason: {type(exc).__name__}: {exc}")
    return "\n".join(lines)


@mcp.tool()
def sync_and_search_email_memory(
    search_query: str,
    sync_query: str = "newer_than:7d",
    source: str = "gmail",
    limit: int = 50,
    k: int = 5,
) -> str:
    """Low-level RAG tool. Prefer email_assistant for natural-language requests."""
    memory = EmailMemory()
    if not memory.enabled:
        return (
            "Vector memory is disabled. Set EMAIL_AGENT_USE_MEMORY=true and "
            "OPENAI_API_KEY in .env."
        )

    email_source = make_source(source)
    emails = email_source.fetch(query=sync_query, limit=limit)
    added = memory.add(emails, strict=True)
    results = memory.search(search_query, k=k, strict=True)

    sections = [
        "# Email Memory Sync And Search",
        f"Sync query: {sync_query}",
        f"Fetched emails: {len(emails)}",
        f"Upserted in vector DB: {added}",
        f"Search query: {search_query}",
        f"Results: {len(results)}",
        "Note: this tool syncs a limited Gmail result set, then performs semantic "
        "vector search. It is not an exact Gmail count. Use search_gmail for exact "
        "sender/date/keyword filtering.",
    ]
    for index, result in enumerate(results, start=1):
        sections.append(f"## Result {index}\n{result}")
    return "\n\n".join(sections)


def _route_task(task: str) -> str:
    lowered = task.lower()
    exact_markers = [
        "几封",
        "多少封",
        "数量",
        "统计",
        "count",
        "how many",
        "from:",
        "发件人",
    ]
    semantic_markers = [
        "相关",
        "类似",
        "记忆",
        "历史",
        "以前",
        "semantic",
        "memory",
        "rag",
    ]
    if any(marker in lowered for marker in exact_markers):
        return "exact_gmail"
    if any(marker in lowered for marker in semantic_markers):
        return "semantic_memory"
    return "summary"


def _gmail_query_from_task(task: str) -> str:
    parts = [_time_query_from_task(task, default="newer_than:7d")]
    lowered = task.lower()
    sender_map = {
        "github": "from:github",
        "agoda": "from:agoda",
        "preply": "from:preply",
        "otter": "from:otter",
    }
    for key, query_part in sender_map.items():
        if key in lowered:
            parts.append(query_part)
            break

    keyword = _keyword_from_task(task)
    if keyword and not any(keyword.lower() in part.lower() for part in parts):
        parts.append(keyword)
    return " ".join(parts)


def _time_query_from_task(task: str, default: str) -> str:
    lowered = task.lower()
    if "今天" in lowered or "today" in lowered:
        return "newer_than:1d"
    if "昨天" in lowered or "yesterday" in lowered:
        return "newer_than:2d"
    match = re.search(r"近\s*(\d+)\s*天", task)
    if match:
        return f"newer_than:{match.group(1)}d"
    match = re.search(r"最近\s*(\d+)\s*天", task)
    if match:
        return f"newer_than:{match.group(1)}d"
    match = re.search(r"近\s*(\d+)\s*个?月", task)
    if match:
        return f"newer_than:{int(match.group(1)) * 30}d"
    match = re.search(r"最近\s*(\d+)\s*个?月", task)
    if match:
        return f"newer_than:{int(match.group(1)) * 30}d"
    match = re.search(r"last\s*(\d+)\s*days?", lowered)
    if match:
        return f"newer_than:{match.group(1)}d"
    match = re.search(r"last\s*(\d+)\s*months?", lowered)
    if match:
        return f"newer_than:{int(match.group(1)) * 30}d"
    if "近一周" in lowered or "最近一周" in lowered:
        return "newer_than:7d"
    if "近一个月" in lowered or "最近一个月" in lowered:
        return "newer_than:30d"
    if "近两个月" in lowered or "最近两个月" in lowered:
        return "newer_than:60d"
    return default


def _keyword_from_task(task: str) -> str:
    lowered = task.lower()
    for keyword in ["booking", "invoice", "payment", "billing", "github", "agoda"]:
        if keyword in lowered:
            return keyword
    return ""


def _semantic_query_from_task(task: str) -> str:
    keyword = _keyword_from_task(task)
    return keyword or task


class NoopMemory:
    """Disable vector memory for low-latency tools that should not run embeddings."""

    def add(self, emails, *, strict: bool = False) -> int:
        return 0

    def search(self, question: str, k: int = 3, *, strict: bool = False) -> list[str]:
        return []


if __name__ == "__main__":
    mcp.run(transport=MCP_TRANSPORT)
