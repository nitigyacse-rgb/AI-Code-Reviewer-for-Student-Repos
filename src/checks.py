"""Rule-based repository checks. Every point of the score comes from a visible check."""
from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass

from .models import RepoSnapshot

CODE_EXT = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".cs", ".go", ".rs", ".kt"}
README_NAMES = {"readme.md", "readme.rst", "readme.txt", "readme"}
DEP_FILES = {
    "requirements.txt", "pyproject.toml", "package.json", "environment.yml",
    "pipfile", "pom.xml", "build.gradle", "go.mod", "cargo.toml",
}
JUNK_MARKERS = ("/__pycache__/", "/node_modules/", "/.venv/", "/venv/", "/.idea/", "/.ds_store")
PLACEHOLDER_WORDS = ("your", "example", "placeholder", "xxxx", "<", "...", "changeme")
SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{36}"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']"),
    re.compile(r"(?i)AZURE_OPENAI_API_KEY\s*=\s*[A-Za-z0-9]{20,}"),
]
VAGUE_COMMIT = re.compile(r"^(update|updates|fix|fixes|change|changes|commit|test|asdf|\.+)\s*\d*$", re.I)


@dataclass
class Check:
    category: str
    name: str
    earned: float
    points: float
    advice: str = ""

    @property
    def passed(self) -> bool:
        return self.earned >= self.points - 1e-9


# ---------- helpers ----------

def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def _is_test(path: str) -> bool:
    p = path.lower()
    base = os.path.basename(p)
    return bool(re.search(r"(^|/)(tests?|__tests__)/", p)) or base.startswith("test_") or base.endswith(
        ("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts")
    )


def _is_env_file(path: str) -> bool:
    base = os.path.basename(path).lower()
    return base == ".env" or (
        base.startswith(".env.") and not base.endswith((".example", ".sample", ".template"))
    )


def find_secret_files(files: dict[str, str]) -> list[str]:
    """Paths (never the secret values) that look like they contain credentials."""
    hits = []
    for path, text in files.items():
        if os.path.basename(path).lower().endswith((".example", ".sample", ".template", ".md")):
            continue
        for pat in SECRET_PATTERNS:
            m = pat.search(text)
            if m and not any(w in m.group(0).lower() for w in PLACEHOLDER_WORDS):
                hits.append(path)
                break
    return hits


def redact_secrets(text: str) -> str:
    for pat in SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


def docstring_ratio(files: dict[str, str]) -> float | None:
    """Share of public functions/classes with docstrings in non-test Python files."""
    total = documented = 0
    for path, text in files.items():
        if _ext(path) != ".py" or _is_test(path):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name.startswith("_"):
                    continue
                total += 1
                documented += bool(ast.get_docstring(node))
    return documented / total if total else None


def _readme(s: RepoSnapshot) -> tuple[str, bool]:
    for p in s.paths:
        if "/" not in p and p.lower() in README_NAMES:
            return s.files.get(p, ""), True
    return "", False


# ---------- main entry ----------

def run_checks(s: RepoSnapshot) -> list[Check]:
    checks: list[Check] = []
    add = checks.append
    root = {p.lower() for p in s.paths if "/" not in p}
    readme, has_readme = _readme(s)
    low = readme.lower()

    # Documentation (30)
    D = "Documentation"
    add(Check(D, "README exists", 8 if has_readme else 0, 8,
              "Add a README.md that explains what the project does."))
    add(Check(D, "README has enough detail", 6 * min(len(readme) / 500, 1), 6,
              "Explain the problem, the features, and how it works (aim for 500+ characters)."))
    has_run = any(k in low for k in (
        "install", "usage", "getting started", "how to run", "run locally", "pip install", "npm install"))
    add(Check(D, "README explains how to run it", 8 if has_run else 0, 8,
              "Add setup and run steps so anyone can try your project in two minutes."))
    has_visual = bool(re.search(r"!\[[^\]]*\]\([^)]+\)|<img\s", readme))
    add(Check(D, "README has a screenshot or demo", 4 if has_visual else 0, 4,
              "Add a screenshot or GIF. It's the first thing reviewers look at."))
    has_why = any(k in low for k in ("why", "about", "overview", "features", "problem", "introduction"))
    add(Check(D, "README explains the purpose", 4 if has_why else 0, 4,
              "Add a short 'Why I built it' or Overview section."))

    # Repo hygiene (25)
    H = "Repo hygiene"
    add(Check(H, ".gitignore present", 6 if ".gitignore" in root else 0, 6,
              "Add a .gitignore so caches, virtual environments and secrets stay out of the repo."))
    has_license = any(r.startswith(("license", "licence")) for r in root)
    add(Check(H, "License present", 4 if has_license else 0, 4,
              "Add a LICENSE file (MIT is a common choice for student projects)."))
    env_files = [p for p in s.paths if _is_env_file(p)]
    add(Check(H, "No .env file committed", 0 if env_files else 6, 6,
              f"Remove {', '.join(env_files[:3])} from the repo and commit a .env.example instead."
              if env_files else ""))
    secret_files = find_secret_files(s.files)
    add(Check(H, "No credentials in code", 0 if secret_files else 6, 6,
              f"Possible secret found in: {', '.join(secret_files[:3])}. Remove it and rotate the key."
              if secret_files else ""))
    junk = [p for p in s.paths if p.lower().endswith(".pyc") or any(m in "/" + p.lower() for m in JUNK_MARKERS)]
    add(Check(H, "No generated files committed", 0 if junk else 3, 3,
              f"Remove generated files such as {junk[0]} and list them in .gitignore." if junk else ""))

    # Code quality (30)
    C = "Code quality"
    add(Check(C, "Tests included", 10 if any(_is_test(p) for p in s.paths) else 0, 10,
              "Add a tests/ folder with a few simple tests."))
    has_deps = any(r in DEP_FILES for r in root)
    add(Check(C, "Dependencies listed", 6 if has_deps else 0, 6,
              "Add requirements.txt (or package.json) so others can install your dependencies."))
    ratio = docstring_ratio(s.files)
    if ratio is not None:
        add(Check(C, "Functions and classes have docstrings", 7 * min(ratio / 0.5, 1), 7,
                  f"Only {ratio:.0%} of public functions have docstrings. Aim for at least half."))
    long_files = [p for p, t in s.files.items() if _ext(p) in CODE_EXT and t.count("\n") + 1 > 400]
    add(Check(C, "No very long files", 0 if long_files else 4, 4,
              f"{long_files[0]} is over 400 lines. Split it into smaller modules." if long_files else ""))
    code_files = [p for p in s.paths if _ext(p) in CODE_EXT]
    add(Check(C, "Code split into modules", 3 if len(code_files) >= 2 else 0, 3,
              "Split code into several modules (for example a src/ folder) instead of one big file."))

    # Git history (15, only when commit data is available)
    if "commit_count" in s.meta:
        G = "Git history"
        n = s.meta["commit_count"]
        add(Check(G, "Several commits", 8 * min(n / 5, 1), 8,
                  "Commit in small steps (aim for 5+) so your history shows how the project grew."))
        msgs = s.meta.get("commit_messages", [])
        if msgs:
            def good(m: str) -> bool:
                m = m.strip()
                return len(m) >= 8 and not VAGUE_COMMIT.match(m) and not m.lower().startswith("add files via upload")
            ratio_good = sum(good(m) for m in msgs) / len(msgs)
            add(Check(G, "Descriptive commit messages", 7 * ratio_good, 7,
                      "Use messages like 'Add FAISS vector store' instead of 'update' or 'Add files via upload'."))
    return checks


def summarize(checks: list[Check]) -> tuple[int, dict[str, tuple[float, float]]]:
    total = sum(c.points for c in checks)
    earned = sum(c.earned for c in checks)
    by_cat: dict[str, tuple[float, float]] = {}
    for c in checks:
        e, t = by_cat.get(c.category, (0.0, 0.0))
        by_cat[c.category] = (e + c.earned, t + c.points)
    return (round(100 * earned / total) if total else 0), by_cat


def grade(score: int) -> str:
    if score >= 85:
        return "Excellent"
    if score >= 70:
        return "Good"
    if score >= 50:
        return "Needs work"
    return "Getting started"
