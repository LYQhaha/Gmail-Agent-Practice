from __future__ import annotations

import os
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .email_sources import EmailSource, GmailEmailSource, MockEmailSource
from .models import Email
from .vector_memory import EmailMemory


class AgentState(TypedDict):
    query: str
    limit: int
    emails: list[Email]
    retrieved_context: list[str]
    analysis: str
    report: str
    error: str


def build_email_agent(source: EmailSource, memory: EmailMemory | None = None):
    memory = memory or EmailMemory()

    def fetch_emails(state: AgentState) -> dict:
        try:
            emails = source.fetch(query=state["query"], limit=state["limit"])
            memory.add(emails)
            return {"emails": emails, "error": ""}
        except Exception as exc:
            return {
                "emails": [],
                "error": f"{type(exc).__name__}: {exc}",
            }

    def retrieve_context(state: AgentState) -> dict:
        context = memory.search(state["query"], k=3)
        return {"retrieved_context": context}

    def analyze_emails(state: AgentState) -> dict:
        if state.get("error"):
            return {
                "analysis": (
                    "Email fetch failed before analysis.\n\n"
                    f"Reason: {state['error']}"
                )
            }
        if _llm_enabled():
            try:
                return {"analysis": _llm_analysis(state)}
            except Exception as exc:
                fallback = _rule_based_analysis(state["emails"])
                return {
                    "analysis": (
                        "OpenAI call failed, so I used the beginner rule-based "
                        f"summary instead.\n\nReason: {type(exc).__name__}: {exc}\n\n"
                        f"{fallback}"
                    )
                }
        return {"analysis": _rule_based_analysis(state["emails"])}

    def format_report(state: AgentState) -> dict:
        email_lines = "\n".join(
            f"- [{email.date}] {email.sender}: {email.subject}"
            for email in state["emails"]
        )
        report = (
            "# Email Agent Report\n\n"
            f"Query: {state['query'] or '(none)'}\n\n"
            f"Error: {state.get('error') or '(none)'}\n\n"
            "## Emails checked\n"
            f"{email_lines or '- No emails found'}\n\n"
            "## Analysis\n"
            f"{state['analysis']}\n"
        )
        return {"report": report}

    graph = StateGraph(AgentState)
    graph.add_node("fetch_emails", fetch_emails)
    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("analyze_emails", analyze_emails)
    graph.add_node("format_report", format_report)

    graph.add_edge(START, "fetch_emails")
    graph.add_edge("fetch_emails", "retrieve_context")
    graph.add_edge("retrieve_context", "analyze_emails")
    graph.add_edge("analyze_emails", "format_report")
    graph.add_edge("format_report", END)
    return graph.compile()


def make_source(name: str) -> EmailSource:
    if name == "gmail":
        return GmailEmailSource()
    if name == "mock":
        return MockEmailSource()
    raise ValueError(f"Unknown email source: {name}")


def _llm_analysis(state: AgentState) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    model = ChatOpenAI(model=os.getenv("EMAIL_AGENT_MODEL", "gpt-4.1-mini"))
    emails = "\n\n".join(email.as_text() for email in state["emails"])
    context = "\n\n".join(state["retrieved_context"])
    messages = [
        SystemMessage(
            content=(
                "You are a careful email assistant. Summarize important messages, "
                "identify action items, deadlines, and likely low-priority emails. "
                "Never invent details that are not in the emails."
            )
        ),
        HumanMessage(
            content=(
                f"User query: {state['query']}\n\n"
                f"Retrieved older context:\n{context or '(none)'}\n\n"
                f"New emails:\n{emails or '(none)'}\n\n"
                "Return concise bullet points."
            )
        ),
    ]
    return model.invoke(messages).content


def _llm_enabled() -> bool:
    flag = os.getenv("EMAIL_AGENT_USE_LLM", "false").strip().lower()
    return flag in {"1", "true", "yes", "on"} and bool(os.getenv("OPENAI_API_KEY"))


def _rule_based_analysis(emails: list[Email]) -> str:
    if not emails:
        return "No matching emails were found."

    urgent_words = ["due", "deadline", "failed", "required", "invoice", "action"]
    action_items = []
    low_priority = []

    for email in emails:
        text = f"{email.subject} {email.snippet}".lower()
        if any(word in text for word in urgent_words):
            action_items.append(f"- Action: {email.subject} ({email.sender})")
        else:
            low_priority.append(f"- Review later: {email.subject} ({email.sender})")

    sections = []
    if action_items:
        sections.append("Important / action needed:\n" + "\n".join(action_items))
    if low_priority:
        sections.append("Lower priority:\n" + "\n".join(low_priority))
    return "\n\n".join(sections)
