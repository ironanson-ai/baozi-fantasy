"""讀取 Streamlit Secrets（沒有設定檔時不會出錯）。"""
from __future__ import annotations

import os

import streamlit as st


def secret(name: str, default: str = "") -> str:
    try:
        v = st.secrets.get(name, default)
    except Exception:  # noqa: BLE001  沒有 secrets 檔
        v = default
    return str(v or os.environ.get(name, "") or default).strip()


def ai_key() -> str:
    return secret("ANTHROPIC_API_KEY")


def ai_model() -> str | None:
    return secret("AI_MODEL") or None
