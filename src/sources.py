"""Load a repo either from a GitHub URL or from an uploaded ZIP."""
from __future__ import annotations

import io
import os
import re
import zipfile
from urllib.parse import quote

from .models import RepoSnapshot

API = "https://api.github.com"
MAX_FILE_BYTES = 200_000
MAX_FETCH = 80

TEXT_EXT = {
    ".py", ".md", ".txt", ".json", ".yml", ".yaml", ".toml", ".cfg", ".ini",
    ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".h", ".cs", ".go",
    ".rs", ".kt", ".html", ".css", ".sh", ".example", ".rst",
}
TEXT_NAMES = {"license", "licence", "dockerfile", "makefile", ".gitignore", "readme", "pipfile"}


def _is_text(path: str) -> bool:
    base = os.path.basename(path).lower()
    return (
        os.path.splitext(base)[1] in TEXT_EXT
        or base in TEXT_NAMES
        or base.startswith(".env")
    )


# ---------- ZIP ----------

def _common_prefix(names: list[str]) -> str:
    if not names or not all("/" in n for n in names):
        return ""
    firsts = {n.split("/", 1)[0] for n in names}
    return firsts.pop() + "/" if len(firsts) == 1 else ""


def files_from_zip(data: bytes, name: str = "uploaded-repo") -> RepoSnapshot:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = [
            i for i in zf.infolist()
            if not i.is_dir() and not i.filename.startswith("__MACOSX/")
        ]
        prefix = _common_prefix([i.filename for i in infos])
        paths, files = [], {}
        for info in infos:
            rel = info.filename[len(prefix):]
            if rel.startswith(".git/"):
                continue
            paths.append(rel)
            if _is_text(rel) and info.file_size <= MAX_FILE_BYTES:
                files[rel] = zf.read(info).decode("utf-8", errors="ignore")
    return RepoSnapshot(name=name, paths=paths, files=files, meta={})


# ---------- GitHub ----------

def parse_github_url(url: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", url.strip())
    if not m:
        raise ValueError("That doesn't look like a GitHub repo URL (https://github.com/owner/repo).")
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    return owner, repo


def _check(resp) -> None:
    if resp.status_code == 404:
        raise ValueError("Repo not found. If it's private, add a GitHub token or upload a ZIP instead.")
    if resp.status_code == 403:
        raise ValueError("GitHub rate limit reached. Add a token or upload a ZIP instead.")
    if resp.status_code == 409:
        raise ValueError("This repository is empty.")
    resp.raise_for_status()


def _priority(path: str) -> tuple:
    base = path.lower()
    return (
        0 if os.path.basename(base).startswith("readme") else 1,
        0 if "/" not in path else 1,
        len(path),
    )


def files_from_github(url: str, token: str | None = None) -> RepoSnapshot:
    import requests

    owner, repo = parse_github_url(url)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "repo-reviewer"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    info = requests.get(f"{API}/repos/{owner}/{repo}", headers=headers, timeout=20)
    _check(info)
    branch = info.json()["default_branch"]

    tree = requests.get(
        f"{API}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1", headers=headers, timeout=30
    )
    _check(tree)
    blobs = [x for x in tree.json().get("tree", []) if x["type"] == "blob"]
    paths = [x["path"] for x in blobs]

    candidates = [x for x in blobs if _is_text(x["path"]) and x.get("size", 0) <= MAX_FILE_BYTES]
    candidates.sort(key=lambda x: _priority(x["path"]))

    files = {}
    for x in candidates[:MAX_FETCH]:
        raw = requests.get(
            f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{quote(x['path'])}",
            headers=headers, timeout=20,
        )
        if raw.ok:
            files[x["path"]] = raw.text

    meta = {}
    commits = requests.get(f"{API}/repos/{owner}/{repo}/commits?per_page=100", headers=headers, timeout=20)
    if commits.ok:
        data = commits.json()
        meta = {
            "commit_count": len(data),
            "commit_messages": [c["commit"]["message"].splitlines()[0] for c in data],
        }
    return RepoSnapshot(name=f"{owner}/{repo}", paths=paths, files=files, meta=meta)
