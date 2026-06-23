from __future__ import annotations

import argparse
import os
import socket
import urllib.request
from urllib.parse import urlparse

from dotenv import load_dotenv

from .graph import build_email_agent, make_source
from .vector_memory import EmailMemory


def main() -> None:
    load_dotenv(override=True)
    _mirror_proxy_vars()

    parser = argparse.ArgumentParser(description="Check email with a LangGraph agent.")
    parser.add_argument(
        "--source",
        choices=["mock", "gmail"],
        default="mock",
        help="Use mock sample emails first, then switch to gmail after OAuth setup.",
    )
    parser.add_argument(
        "--query",
        default="",
        help='Search text for mock mode, or Gmail query such as "newer_than:7d is:unread".',
    )
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--sync-memory",
        action="store_true",
        help="Fetch emails and store them in the Chroma vector database.",
    )
    parser.add_argument(
        "--memory-search",
        default="",
        help="Search the Chroma vector database without fetching new emails.",
    )
    parser.add_argument(
        "--sync-before-search",
        action="store_true",
        help="Fetch emails into Chroma before running --memory-search.",
    )
    parser.add_argument(
        "--memory-k",
        type=int,
        default=5,
        help="Number of vector search results to return.",
    )
    parser.add_argument(
        "--memory-status",
        action="store_true",
        help="Check whether vector memory and Chroma are configured correctly.",
    )
    parser.add_argument(
        "--network-check",
        action="store_true",
        help="Check whether Python can reach Google APIs through the configured proxy.",
    )
    args = parser.parse_args()

    if args.network_check:
        _network_check()
        return

    if args.memory_status:
        _memory_status()
        return

    if args.memory_search and args.sync_before_search:
        _sync_memory(args.source, args.query, args.limit)
        print()
        _search_memory(args.memory_search, args.memory_k)
        return

    if args.memory_search:
        _search_memory(args.memory_search, args.memory_k)
        return

    if args.sync_memory:
        _sync_memory(args.source, args.query, args.limit)
        return

    app = build_email_agent(make_source(args.source))
    result = app.invoke(
        {
            "query": args.query,
            "limit": args.limit,
            "emails": [],
            "retrieved_context": [],
            "analysis": "",
            "report": "",
            "error": "",
        }
    )
    print(result["report"])


def _mirror_proxy_vars() -> None:
    for upper, lower in (
        ("HTTP_PROXY", "http_proxy"),
        ("HTTPS_PROXY", "https_proxy"),
    ):
        value = os.getenv(upper) or os.getenv(lower)
        if value:
            os.environ[upper] = value
            os.environ[lower] = value


def _network_check() -> None:
    proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    print(f"HTTPS proxy: {proxy or '(not set)'}")

    if proxy:
        parsed = urlparse(proxy)
        host = parsed.hostname
        port = parsed.port
        if host and port:
            try:
                with socket.create_connection((host, port), timeout=5):
                    print(f"Local proxy port: OK ({host}:{port})")
            except OSError as exc:
                print(f"Local proxy port: FAILED ({host}:{port})")
                print(f"Reason: {type(exc).__name__}: {exc}")
                return

    try:
        with urllib.request.urlopen(
            "https://gmail.googleapis.com/$discovery/rest?version=v1",
            timeout=15,
        ) as response:
            print(f"Google API HTTPS: OK ({response.status})")
    except Exception as exc:
        print("Google API HTTPS: FAILED")
        print(f"Reason: {type(exc).__name__}: {exc}")


def _sync_memory(source_name: str, query: str, limit: int) -> None:
    memory = EmailMemory()
    if not memory.enabled:
        print("Vector memory is disabled.")
        print("Set EMAIL_AGENT_USE_MEMORY=true and OPENAI_API_KEY in .env.")
        return

    source = make_source(source_name)
    emails = source.fetch(query=query, limit=limit)
    added = memory.add(emails, strict=True)
    print(f"Fetched emails: {len(emails)}")
    print(f"Stored in vector DB: {added}")
    print(f"Vector DB directory: {memory.vector_dir}")


def _search_memory(question: str, k: int) -> None:
    memory = EmailMemory()
    if not memory.enabled:
        print("Vector memory is disabled.")
        print("Set EMAIL_AGENT_USE_MEMORY=true and OPENAI_API_KEY in .env.")
        return

    results = memory.search(question, k=k, strict=True)
    print(f"Query: {question}")
    print(f"Results: {len(results)}")
    for index, result in enumerate(results, start=1):
        print(f"\n--- Result {index} ---")
        print(result)


def _memory_status() -> None:
    memory = EmailMemory()
    print(f"Enabled: {memory.enabled}")
    print(f"Vector DB directory: {memory.vector_dir}")
    print(f"Embedding model: {memory.embedding_model}")
    try:
        store = memory._get_store()
        print("Chroma initialization: OK")
        print(f"Stored documents: {store._collection.count()}")
    except Exception as exc:
        print("Chroma initialization: FAILED")
        print(f"Reason: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
