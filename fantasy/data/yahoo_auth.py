"""Yahoo OAuth 2.0 登入。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets as pysecrets
import threading
import time
from urllib.parse import urlencode

import requests

AUTH_URL = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
STATE_MAX_AGE = 15 * 60


class AuthError(Exception):
    pass


def make_state(secret: str) -> str:
    """登入會開新分頁，session 不同，所以用簽章 + 時間戳驗證 state。"""
    ts = str(int(time.time()))
    nonce = pysecrets.token_hex(6)
    sig = hmac.new(secret.encode(), f"{ts}.{nonce}".encode(), hashlib.sha256).hexdigest()[:20]
    return f"{ts}.{nonce}.{sig}"


def check_state(secret: str, state: str | None) -> str:
    """回傳 ok / expired / bad。"""
    try:
        ts, nonce, sig = (state or "").split(".")
    except ValueError:
        return "bad"
    good = hmac.new(secret.encode(), f"{ts}.{nonce}".encode(), hashlib.sha256).hexdigest()[:20]
    if not hmac.compare_digest(good, sig):
        return "bad"
    if time.time() - int(ts) > STATE_MAX_AGE:
        return "expired"
    return "ok"


def auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
         "language": "zh-tw", "state": state}
    return f"{AUTH_URL}?{urlencode(q)}"


def _token_request(client_id: str, client_secret: str, data: dict) -> dict:
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    r = requests.post(TOKEN_URL, data=data, timeout=20,
                      headers={"Authorization": f"Basic {basic}",
                               "Content-Type": "application/x-www-form-urlencoded"})
    if r.status_code != 200:
        raise AuthError(f"Yahoo 回應 {r.status_code}：{r.text[:200]}")
    tok = r.json()
    tok["expires_at"] = time.time() + float(tok.get("expires_in", 3600)) - 60
    return tok


def exchange_code(client_id: str, client_secret: str, redirect_uri: str, code: str) -> dict:
    return _token_request(client_id, client_secret, {
        "grant_type": "authorization_code", "redirect_uri": redirect_uri, "code": code})


def refresh(client_id: str, client_secret: str, refresh_token: str, redirect_uri: str = "oob") -> dict:
    tok = _token_request(client_id, client_secret, {
        "grant_type": "refresh_token", "redirect_uri": redirect_uri,
        "refresh_token": refresh_token})
    tok.setdefault("refresh_token", refresh_token)
    return tok


class TokenManager:
    """保存 access token，過期（約 1 小時）自動用 refresh token 換新。"""

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, token: dict):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.token = token
        self._lock = threading.Lock()

    @property
    def refresh_token(self) -> str:
        return self.token.get("refresh_token", "")

    def access_token(self, force: bool = False) -> str:
        with self._lock:  # 多個請求同時跑時，只換一次 token
            if force or time.time() >= float(self.token.get("expires_at", 0)):
                self.token = refresh(self.client_id, self.client_secret, self.refresh_token,
                                     self.redirect_uri)
            return self.token["access_token"]
