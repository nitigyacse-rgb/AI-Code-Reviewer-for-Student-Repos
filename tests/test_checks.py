import io
import zipfile

from src.checks import docstring_ratio, find_secret_files, grade, run_checks, summarize
from src.models import RepoSnapshot
from src.sources import files_from_zip

GOOD_README = (
    "# Demo\n\n## Why I built it\nA tool that helps students.\n\n## Install\n"
    "pip install -r requirements.txt\n\n![demo](docs/demo.png)\n" + "More detail here. " * 40
)
GOOD_CODE = 'def add(a, b):\n    """Add two numbers."""\n    return a + b\n'


def good_snapshot():
    paths = [
        "README.md", ".gitignore", "LICENSE", "requirements.txt", "app.py",
        "src/core.py", "tests/test_core.py",
    ]
    files = {
        "README.md": GOOD_README,
        "app.py": GOOD_CODE,
        "src/core.py": GOOD_CODE,
        "tests/test_core.py": "def test_x():\n    assert True\n",
    }
    meta = {
        "commit_count": 8,
        "commit_messages": ["Add core module with tests", "Add Streamlit interface"] * 4,
    }
    return RepoSnapshot("demo", paths, files, meta)


def by_name(checks):
    return {c.name: c for c in checks}


def test_good_repo_scores_high():
    score, _ = summarize(run_checks(good_snapshot()))
    assert score >= 85


def test_bad_repo_scores_low_and_flags_secrets():
    snap = RepoSnapshot(
        "bad", [".env", "app.py"],
        {"app.py": "x = 1\n", ".env": "AZURE_OPENAI_API_KEY=abcdefghijklmnopqrstuvwxyz123456\n"},
    )
    checks = run_checks(snap)
    score, _ = summarize(checks)
    named = by_name(checks)
    assert score < 40
    assert not named["No .env file committed"].passed
    assert not named["No credentials in code"].passed
    assert ".env" in named["No credentials in code"].advice
    assert "abcdefghijklmnop" not in named["No credentials in code"].advice


def test_secret_detection_ignores_placeholders():
    assert find_secret_files({"config.py": 'api_key = "your-api-key-goes-here"'}) == []
    assert find_secret_files({"config.py": 'API_KEY = "a8f3k2j5h6g7d8s9a0q1"'}) == ["config.py"]
    assert find_secret_files({"README.md": 'API_KEY = "a8f3k2j5h6g7d8s9a0q1"'}) == []


def test_vague_commit_messages_score_zero():
    snap = good_snapshot()
    snap.meta = {"commit_count": 2, "commit_messages": ["Add files via upload", "update"]}
    named = by_name(run_checks(snap))
    assert named["Descriptive commit messages"].earned == 0
    assert 0 < named["Several commits"].earned < 8


def test_git_checks_skipped_without_metadata():
    snap = good_snapshot()
    snap.meta = {}
    assert all(c.category != "Git history" for c in run_checks(snap))


def test_docstring_ratio():
    files = {"a.py": 'def f():\n    """Doc."""\n\ndef g():\n    pass\n\ndef _h():\n    pass\n'}
    assert docstring_ratio(files) == 0.5
    assert docstring_ratio({"a.js": "x"}) is None


def test_zip_strips_top_folder_and_skips_git():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("proj/README.md", "# Hi")
        zf.writestr("proj/src/a.py", "x = 1")
        zf.writestr("proj/.git/config", "[core]")
        zf.writestr("__MACOSX/proj/._README.md", "junk")
    snap = files_from_zip(buf.getvalue(), "proj")
    assert sorted(snap.paths) == ["README.md", "src/a.py"]
    assert snap.files["README.md"] == "# Hi"


def test_grade_labels():
    assert grade(90) == "Excellent"
    assert grade(72) == "Good"
    assert grade(55) == "Needs work"
    assert grade(10) == "Getting started"
