"""Errors the service raises; the API turns them into {"error", "detail", ...} bodies."""
from __future__ import annotations


class DomainError(Exception):
    def __init__(self, status: int, code: str, detail: str, **extra):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra


class AlreadySaved(Exception):
    """This change was saved before, in `commit` (spec 060). Not a failure: the caller gets that commit as its answer."""

    def __init__(self, commit: str, items: list[str]):
        super().__init__(f"already saved in {commit}")
        self.commit, self.items = commit, items
