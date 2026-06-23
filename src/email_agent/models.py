from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Email:
    id: str
    sender: str
    subject: str
    date: str
    snippet: str

    def as_text(self) -> str:
        return (
            f"From: {self.sender}\n"
            f"Date: {self.date}\n"
            f"Subject: {self.subject}\n"
            f"Body: {self.snippet}"
        )
