import streamlit as st

st.set_page_config(page_title="包子 Fantasy 分析", page_icon="🏀", layout="centered",
                   initial_sidebar_state="collapsed")

from fantasy.ui.app import main  # noqa: E402

main()
