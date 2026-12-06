"""Errors the service raises; the API turns them into {"error", "detail", ...} bodies."""
from __future__ import annotations


class DomainError(Exception):
    def __init__(self, status: int, code: str, detail: str, **extra):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra
