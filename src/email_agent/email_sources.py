from __future__ import annotations

import base64
import json
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterable

from .models import Email


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class EmailSource(ABC):
    @abstractmethod
    def fetch(self, query: str, limit: int) -> list[Email]:
        """Return recent emails matching a provider-specific query."""


class MockEmailSource(EmailSource):
    def __init__(self, path: str = "data/sample_emails.json") -> None:
        self.path = Path(path)

    def fetch(self, query: str, limit: int) -> list[Email]:
        rows = json.loads(self.path.read_text(encoding="utf-8"))
        emails = [
            Email(
                id=row["id"],
                sender=row["from"],
                subject=row["subject"],
                date=row["date"],
                snippet=row["snippet"],
            )
            for row in rows
        ]
        if query:
            lowered = query.lower()
            emails = [
                email
                for email in emails
                if lowered in email.subject.lower()
                or lowered in email.sender.lower()
                or lowered in email.snippet.lower()
            ] or emails
        return emails[:limit]


class GmailEmailSource(EmailSource):
    """Read-only Gmail source using Google's desktop OAuth flow."""

    scopes = ["https://www.googleapis.com/auth/gmail.readonly"]

    def __init__(
        self,
        credentials_file: str | None = None,
        token_file: str | None = None,
    ) -> None:
        self.credentials_file = _project_path(
            credentials_file or os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json")
        )
        self.token_file = _project_path(
            token_file or os.getenv("GMAIL_TOKEN_FILE", "token.json")
        )

    def fetch(self, query: str, limit: int) -> list[Email]:
        session = self._build_session()
        response = session.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            params={"q": _normalize_gmail_query(query), "maxResults": limit},
            timeout=30,
        )
        _raise_with_google_error(response)
        data = response.json()
        messages = data.get("messages", [])
        return [self._get_message(session, item["id"]) for item in messages]

    def _build_session(self):
        from google.auth.transport.requests import AuthorizedSession, Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow

        creds = None
        if Path(self.token_file).exists():
            creds = Credentials.from_authorized_user_file(self.token_file, self.scopes)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file, self.scopes
                )
                creds = flow.run_local_server(port=0)
            Path(self.token_file).write_text(creds.to_json(), encoding="utf-8")

        session = AuthorizedSession(creds)
        proxies = _proxy_config()
        if proxies:
            session.proxies.update(proxies)
        return session

    def _get_message(self, session, message_id: str) -> Email:
        response = session.get(
            f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
            params={"format": "full"},
            timeout=30,
        )
        _raise_with_google_error(response)
        message = response.json()
        headers = {
            header["name"].lower(): header["value"]
            for header in message.get("payload", {}).get("headers", [])
        }
        return Email(
            id=message_id,
            sender=headers.get("from", "(unknown sender)"),
            subject=headers.get("subject", "(no subject)"),
            date=headers.get("date", ""),
            snippet=self._extract_text(message.get("payload", {}))
            or message.get("snippet", ""),
        )

    def _extract_text(self, payload: dict) -> str:
        bodies = list(self._walk_payload(payload))
        return "\n".join(part for part in bodies if part).strip()

    def _walk_payload(self, payload: dict) -> Iterable[str]:
        mime_type = payload.get("mimeType", "")
        body = payload.get("body", {})
        data = body.get("data")
        if data and mime_type == "text/plain":
            yield base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        for part in payload.get("parts", []):
            yield from self._walk_payload(part)


def _proxy_config() -> dict[str, str]:
    proxies = {}
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    if http_proxy:
        proxies["http"] = http_proxy
    if https_proxy:
        proxies["https"] = https_proxy
    return proxies


def _project_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str(PROJECT_ROOT / path)


def _normalize_gmail_query(query: str) -> str:
    query = (query or "newer_than:7d").strip()
    replacements = {
        "newer:7d": "newer_than:7d",
        "newer:30d": "newer_than:30d",
        "newer:365d": "newer_than:365d",
    }
    return replacements.get(query, query)


def _raise_with_google_error(response) -> None:
    if response.ok:
        return
    try:
        payload = response.json()
        error = payload.get("error", {})
        message = error.get("message") or response.text
        status = error.get("status")
        reason = ""
        details = error.get("details") or []
        if details and isinstance(details, list):
            reason = details[0].get("reason", "")
        extra = " | ".join(part for part in (status, reason, message) if part)
    except ValueError:
        extra = response.text
    raise RuntimeError(f"Google API error {response.status_code}: {extra}")
