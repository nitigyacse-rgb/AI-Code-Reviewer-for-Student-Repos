# 🔍 Student Repo Reviewer

Paste a GitHub URL (or upload a ZIP) and get a clear, explainable review of a student project: documentation, repo hygiene, code quality, and git history, with a score out of 100 and concrete fixes. An optional Azure OpenAI review adds code-level feedback.

## Why I built it
Students often push projects without a good README, tests, or a clean history, and don't realize why recruiters skip them. This tool tells you exactly what to fix.

## How it works
```
GitHub URL (API) or ZIP upload -> repo snapshot (paths, text files, commit history)
Rule-based checks -> score by category + advice for every failed check
Optional: top 3 code files (secrets redacted) -> Azure OpenAI -> 5 improvements
```

| Category | Points | Examples |
|---|---|---|
| Documentation | 30 | README detail, run steps, screenshot, purpose |
| Repo hygiene | 25 | .gitignore, license, no `.env` or secrets committed |
| Code quality | 30 | tests, dependency file, docstrings, file length, modules |
| Git history | 15 | number of commits, descriptive messages (GitHub URL only) |

ZIP uploads skip the git check and the score is scaled to the remaining checks.

## Tech stack
Python, Streamlit, GitHub REST API, Azure OpenAI (optional)

## Run locally
```bash
git clone https://github.com/<your-username>/repo-reviewer.git
cd repo-reviewer
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # optional: GitHub token and Azure OpenAI settings
streamlit run app.py
```

## Tests
```bash
pytest
```

## Responsible AI notes
- The score is rule-based and explainable: every point comes from a visible check, and the AI review is clearly separate.
- The score is guidance for learning, not a judgment of a student or a grade.
- Secret findings only report file names, never the secret itself, and secrets are redacted before any code is sent to Azure OpenAI.
- The AI review is opt-in and sends at most 3 files. Nothing is stored.
- Limitations: heuristics can be wrong (for example, tests in unusual folders), only 80 text files under 200 KB are read, and the unauthenticated GitHub API allows about 60 requests per hour.

## Roadmap
- [ ] Notebook (.ipynb) support for data science projects
- [ ] Per-language checks (linting, type hints)
- [ ] Review a pull request instead of a whole repo
- [ ] Deploy on Azure App Service

## Demo
_Add a screenshot or GIF here (docs/demo.gif)._

## License
MIT
