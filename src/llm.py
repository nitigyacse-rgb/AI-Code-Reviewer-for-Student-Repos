"""Optional AI review with Azure OpenAI. Secrets are redacted before anything is sent."""
from __future__ import annotations

import os

from .checks import CODE_EXT, Check, _ext, _is_test, redact_secrets
from .models import RepoSnapshot

REQUIRED = ("AZURE_OPENAI_API_KEY", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_DEPLOYMENT")

SYSTEM_PROMPT = (
    "You are a friendly senior engineer reviewing a student's project. "
    "Give at most 5 specific, actionable improvements, most important first. "
    "Refer only to code and files you were given and never invent files or functions. "
    "Be encouraging, mention one thing done well, and keep it under 250 words."
)


def llm_available() -> bool:
    return all(os.getenv(k) for k in REQUIRED)


def pick_files(files: dict[str, str], max_files: int = 3, max_chars: int = 5000) -> list[tuple[str, str]]:
    code = [(p, t) for p, t in files.items() if _ext(p) in CODE_EXT and not _is_test(p)]
    code.sort(key=lambda x: len(x[1]), reverse=True)
    return [(p, redact_secrets(t[:max_chars])) for p, t in code[:max_files]]


def ai_review(snapshot: RepoSnapshot, checks: list[Check]) -> str | None:
    if not llm_available():
        return None
    from openai import AzureOpenAI

    chosen = pick_files(snapshot.files)
    if not chosen:
        return "No code files were found to review."
    failed = "\n".join(f"- {c.name}: {c.advice}" for c in checks if not c.passed) or "None"
    code_block = "\n\n".join(f"### {p}\n```\n{t}\n```" for p, t in chosen)

    client = AzureOpenAI(
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
    )
    resp = client.chat.completions.create(
        model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Automated checks that failed:\n{failed}\n\nCode:\n{code_block}"},
        ],
        temperature=0.3,
    )
    return resp.choices[0].message.content
