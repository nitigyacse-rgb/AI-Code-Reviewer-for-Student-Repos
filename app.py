import os

import streamlit as st
from dotenv import load_dotenv

from src.checks import grade, run_checks, summarize
from src.llm import ai_review, llm_available
from src.report import to_markdown
from src.sources import files_from_github, files_from_zip

load_dotenv()

st.set_page_config(page_title="Student Repo Reviewer", page_icon="🔍")
st.title("🔍 Student Repo Reviewer")
st.caption("Get a clear, explainable review of your GitHub project before a recruiter does.")

tab_url, tab_zip = st.tabs(["GitHub URL", "Upload ZIP"])
with tab_url:
    url = st.text_input("Public GitHub repo URL", placeholder="https://github.com/user/repo")
    token = st.text_input("GitHub token (optional)", type="password",
                          help="Raises the rate limit and allows private repos. Not stored.")
    go_url = st.button("Review repo")
with tab_zip:
    zip_file = st.file_uploader("Upload your repo as a .zip", type="zip")
    go_zip = st.button("Review ZIP")

if go_url or go_zip:
    try:
        with st.spinner("Reading repository..."):
            if go_url:
                snapshot = files_from_github(url, token or os.getenv("GITHUB_TOKEN"))
            elif zip_file is not None:
                snapshot = files_from_zip(zip_file.getvalue(), zip_file.name.rsplit(".", 1)[0])
            else:
                st.warning("Upload a .zip file first.")
                st.stop()
        st.session_state["snapshot"] = snapshot
        st.session_state["ai"] = None
    except Exception as e:  # show any loading problem to the user instead of crashing
        st.error(str(e))
        st.stop()

snapshot = st.session_state.get("snapshot")
if snapshot:
    checks = run_checks(snapshot)
    score, by_cat = summarize(checks)
    label = grade(score)

    st.header(snapshot.name)
    st.metric("Score", f"{score}/100", label)
    st.progress(score / 100)
    if "commit_count" not in snapshot.meta:
        st.caption("Git history isn't checked for ZIP uploads. Use the GitHub URL to include it.")

    for cat, (e, t) in by_cat.items():
        st.subheader(f"{cat} ({e:.0f}/{t:.0f})")
        st.progress(e / t)
        for c in checks:
            if c.category == cat:
                st.write(("✅ " if c.passed else "⚠️ ") + c.name)
                if not c.passed:
                    st.caption(c.advice)

    st.subheader("🤖 AI review (optional)")
    if llm_available():
        st.caption("Sends up to 3 code files (with secrets redacted) to your Azure OpenAI deployment.")
        if st.button("Get AI review"):
            with st.spinner("Reviewing..."):
                st.session_state["ai"] = ai_review(snapshot, checks)
        if st.session_state.get("ai"):
            st.markdown(st.session_state["ai"])
    else:
        st.info("Add Azure OpenAI settings to .env to enable this. The rule-based review above works without it.")

    st.download_button(
        "Download report (.md)",
        to_markdown(snapshot.name, score, label, by_cat, checks, st.session_state.get("ai")),
        file_name="repo-review.md",
    )
