#!/usr/bin/env python3
"""统一鉴权解析：OAuth 优先 + 老 api_key 回退（1.8.15 · 2026-12-24）.

模式：
  --auth-mode oauth    只用 OAuth（无 token → 引导 oauth.py login，不回退 api_key）
  --auth-mode api-key  只用 api_key（环境变量 → ~/.config/dknowc/api_key）
  auto（默认）:
      DKNOWC_API_KEY 环境变量 → api_key（显式环境变量最高优先，不静默切账号）
      有可用 OAuth token / refresh → OAuth
      本机 ~/.config/dknowc/api_key 有 Key → api_key（老用户回退，不打扰）
      否则 → none（新用户：引导 OAuth 登录）

兼容：`DKNOWC_AUTH_MODE` 可作为 --auth-mode 的环境变量等价物。
本模块不改写 api_key 文件；`oauth.py logout` 也不删 api_key。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

API_KEY_ENV = "DKNOWC_API_KEY"
AUTH_MODE_ENV = "DKNOWC_AUTH_MODE"
VALID_MODES = ("auto", "oauth", "api-key")


@dataclass
class AuthResult:
    mode: str = "none"          # oauth | api_key | none
    source: str = ""            # oauth | environment | key_file | ""
    token: str = ""             # access_token 或 api_key；不要打印
    warning: str = ""


def _env_api_key() -> str:
    return (os.environ.get(API_KEY_ENV) or "").strip()


def _file_api_key() -> str:
    """读本机旧 Key 文件（与 api_key.py 同路径；不读 shell 配置）。"""
    try:
        from api_key import api_key_file_path
        p = Path(api_key_file_path())
    except Exception:
        if os.name == "nt":
            base = Path(os.environ.get("APPDATA") or Path.home())
        else:
            base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
        p = base / "dknowc" / "api_key"
    try:
        return p.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _oauth_token():
    """返回 (token, had_state)。token=None 表示未登录或刷新失败。"""
    try:
        from oauth import ensure_token, load_state
        had = bool(load_state().get("tokens"))
        tok = ensure_token()
        return tok, had
    except Exception:
        return None, False


def resolve_auth(mode: str | None = None) -> AuthResult:
    """按优先级解析鉴权凭证（不写任何文件）。"""
    m = (mode or os.environ.get(AUTH_MODE_ENV) or "auto").strip().lower()
    if m in ("api_key", "apikey"):
        m = "api-key"
    if m == "api-key":
        env_key = _env_api_key()
        if env_key:
            return AuthResult("api_key", "environment", env_key)
        fkey = _file_api_key()
        if fkey:
            return AuthResult("api_key", "key_file", fkey)
        return AuthResult("none", "", "", "未配置 API Key（--auth-mode api-key）")
    if m == "oauth":
        tok, _had = _oauth_token()
        if tok:
            return AuthResult("oauth", "oauth", tok)
        return AuthResult("none", "", "", "OAuth 未登录或已过期：请运行 python3 scripts/oauth.py login")

    if m not in ("auto", ""):
        m = "auto"
    # auto：环境变量显式 Key 永远优先
    env_key = _env_api_key()
    if env_key:
        return AuthResult("api_key", "environment", env_key)
    tok, had = _oauth_token()
    if tok:
        return AuthResult("oauth", "oauth", tok)
    fkey = _file_api_key()
    if fkey:
        warn = "OAuth 登录态不可用（未登录/已过期），本次回退使用旧 API Key" if had else ""
        return AuthResult("api_key", "key_file", fkey, warn)
    return AuthResult("none", "", "", "未检测到可用凭证：请运行 python3 scripts/oauth.py login")


def apply_auth(req, mode: str | None = None) -> AuthResult:
    """给 urllib Request 加鉴权头；返回解析结果。"""
    res = resolve_auth(mode)
    if res.mode == "oauth":
        req.add_header("Authorization", f"Bearer {res.token}")
    elif res.mode == "api_key":
        req.add_header("api-key", res.token)
    return res


def auth_snapshot() -> dict:
    """给 initialize 的状态摘要（不含 token 明文）。"""
    res = resolve_auth("auto")
    out = {"auth_mode": res.mode, "auth_source": res.source, "auth_warning": res.warning or None}
    try:
        from oauth import is_logged_in
        out["oauth"] = is_logged_in()
    except Exception:
        out["oauth"] = {"logged_in": False}
    return out
