"""Export the review as a Markdown file."""
from __future__ import annotations

from .checks import Check


def to_markdown(name: str, score: int, label: str, by_cat: dict, checks: list[Check],
                ai_review: str | None = None) -> str:
    lines = [f"# Repo review: {name}", "", f"**Score: {score}/100 ({label})**", ""]
    for cat, (e, t) in by_cat.items():
        lines.append(f"## {cat} ({e:.0f}/{t:.0f})")
        for c in checks:
            if c.category == cat:
                mark = "✅" if c.passed else "⚠️"
                lines.append(f"- {mark} {c.name}" + ("" if c.passed else f": {c.advice}"))
        lines.append("")
    if ai_review:
        lines += ["## AI review", "", ai_review, ""]
    return "\n".join(lines)
