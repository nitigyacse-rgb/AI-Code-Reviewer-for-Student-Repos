from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RepoSnapshot:
    """What we know about a repo: every path, the text of readable files, and git metadata."""

    name: str
    paths: list[str]
    files: dict[str, str]
    meta: dict = field(default_factory=dict)
