#!/usr/bin/env python3
"""深知可信知识服务 · OAuth 登录（Authorization Code + PKCE S256，固定 Public Client）.

正式合同（2026-12-24 平台确认：OAuth 生产已发布）：
- authorize: https://open.dknowc.cn/maas/oauth/authorize
- token:     https://open.dknowc.cn/maas/oauth/token
- client_id: dknowc-skill-oauth（Public Client，无 client_secret）
- 动态 loopback: http://127.0.0.1:{port}/callback（每次 login 先 bind 0 取实端口；
  authorize 与 token 换票使用完全相同的 redirect_uri 字符串）
- scope: maas.invoke；可选 attribution 查询参数（值 = X-Dknowc-Attribution 同款）
- token 存 ~/.config/dknowc/oauth.json（0600）；refresh 轮换、跨进程锁、原子写。
- 同 client 多 Skill 共用同一 oauth.json；老 api_key 保留（由 auth.py 回退，不删除）。

CLI：
    python3 scripts/oauth.py login              # 开浏览器授权（loopback 回调）
    python3 scripts/oauth.py login --no-browser # 只打印授权 URL（仍等回调）
    python3 scripts/oauth.py status             # 登录态摘要（不打印 token）
    python3 scripts/oauth.py refresh            # 强制刷新一次
    python3 scripts/oauth.py logout             # 本地清 oauth token（不动 api_key）
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

CLIENT_ID = "dknowc-skill-oauth"
SCOPE = "maas.invoke"
RESOURCE = "https://mcp.dknowc.cn"
DEFAULT_BASE = "https://open.dknowc.cn/maas"
CALLBACK_PATH = "/callback"
TIMEOUT = 300
SCHEMA_VERSION = 2
HTTP_TIMEOUT = 30


class OAuthError(RuntimeError):
    """OAuth 流程错误。"""


class OAuthDenied(OAuthError):
    """用户在授权页取消/拒绝（callback error=access_denied 等）。"""


def _config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "dknowc"


def state_path() -> Path:
    return _config_dir() / "oauth.json"


def lock_path() -> Path:
    return _config_dir() / "oauth.lock"


def _ensure_config_dir() -> None:
    d = _config_dir()
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass


def _base() -> str:
    return (os.environ.get("DKNOWC_OAUTH_BASE") or DEFAULT_BASE).rstrip("/")


def authorization_endpoint() -> str:
    return os.environ.get("DKNOWC_OAUTH_AUTHORIZE_ENDPOINT") or f"{_base()}/oauth/authorize"


def token_endpoint() -> str:
    return os.environ.get("DKNOWC_OAUTH_TOKEN_ENDPOINT") or f"{_base()}/oauth/token"


def revocation_endpoint() -> str:
    return os.environ.get("DKNOWC_OAUTH_REVOKE_ENDPOINT") or f"{_base()}/oauth/revoke"


# ── 跨进程文件锁（POSIX flock / Windows msvcrt.locking）───────────────────
@contextmanager
def file_lock():
    """排他文件锁（oauth.lock）；lock 文件本身不删。"""
    _ensure_config_dir()
    lp = lock_path()
    fd = os.open(str(lp), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if sys.platform == "win32":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            if sys.platform == "win32":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


# ── 状态读写（0600 原子写）──────────────────────────────────────────────
def load_state() -> dict:
    try:
        d = json.loads(state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_state(data: dict) -> None:
    """原子写：同目录 tempfile → chmod 0600 → fsync → os.replace。调用方应持 file_lock()。"""
    _ensure_config_dir()
    path = state_path()
    fd, tmp = tempfile.mkstemp(prefix=".oauth.", suffix=".tmp", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        if isinstance(exc, OSError):
            raise OAuthError(
                f"OAuth 登录态写盘失败：{exc}；本次授权未完成，请检查 ~/.config/dknowc 目录权限后重试 python3 scripts/oauth.py login。"
            ) from exc
        raise


def _is_current_client(st: dict) -> bool:
    """只认固定 Client 的登录态；旧 DCR 测试版的 oauth.json 当未登录（不删）。"""
    return isinstance(st, dict) and st.get("client_id") == CLIENT_ID


def tokens_of(st: dict) -> dict:
    t = st.get("tokens") if isinstance(st, dict) else None
    return t if isinstance(t, dict) else {}


def _access_valid(tokens: dict, skew: int = 90) -> bool:
    try:
        return bool(tokens.get("access_token")) and int(tokens.get("expires_at") or 0) - skew > int(time.time())
    except Exception:
        return False


# ── HTTP helpers ────────────────────────────────────────────────────────
def _http_json(method: str, url: str, form: Optional[dict] = None,
               data: Optional[dict] = None, timeout: int = HTTP_TIMEOUT) -> tuple[int, dict]:
    hdrs = {"Accept": "application/json", "User-Agent": "dknowc-trusted-search-oauth"}
    body = None
    if data is not None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif form is not None:
        body = urllib.parse.urlencode(form).encode("utf-8")
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.getcode(), json.loads(raw) if raw.strip() else {}
            except Exception:
                return resp.getcode(), {"raw": raw[:500]}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, {"error": "http_error", "body": raw[:500]}
    except Exception as exc:  # noqa: BLE001
        raise OAuthError(f"请求 {url} 失败：{exc}")


def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()).decode().rstrip("=")
    return verifier, challenge


def _attribution_value() -> Optional[str]:
    """OAuth authorize 的 attribution 参数 = 与 X-Dknowc-Attribution 同一个值。"""
    try:
        from attribution import build_attribution_header
        return build_attribution_header()
    except Exception:
        return None


def build_authorize_url(redirect_uri: str, state: str, challenge: str,
                        attribution: Optional[str] = None) -> str:
    pairs = [
        ("response_type", "code"),
        ("client_id", CLIENT_ID),
        ("redirect_uri", redirect_uri),
        ("scope", SCOPE),
        ("state", state),
        ("code_challenge", challenge),
        ("code_challenge_method", "S256"),
        ("resource", RESOURCE),
    ]
    if attribution:
        pairs.append(("attribution", attribution))
    return authorization_endpoint() + "?" + urllib.parse.urlencode(pairs)


# ── 换票 / 刷新 ─────────────────────────────────────────────────────────
def _store_tokens(st: dict, data: dict) -> dict:
    now = int(time.time())
    try:
        expires_in = int(data.get("expires_in") or 3600)
    except Exception:
        expires_in = 3600
    old = tokens_of(st)
    tokens = dict(old)
    tokens.update({
        "access_token": data.get("access_token") or old.get("access_token"),
        "refresh_token": data.get("refresh_token") or old.get("refresh_token"),
        "token_type": data.get("token_type") or "Bearer",
        "scope": data.get("scope") or st.get("scope") or SCOPE,
        "expires_at": now + expires_in,
        "obtained_at": now,
    })
    st["tokens"] = tokens
    st["updated_at"] = now
    return st


def exchange_code(redirect_uri: str, code: str, verifier: str) -> dict:
    """authorization_code → tokens。redirect_uri 必须与 authorize 时逐字一致。"""
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": CLIENT_ID,
        "code_verifier": verifier,
    }
    code_status, data = _http_json("POST", token_endpoint(), form=form)
    if code_status != 200 or not isinstance(data, dict) or not data.get("access_token"):
        raise OAuthError(f"token 交换失败：HTTP {code_status} {str(data)[:240]}")
    with file_lock():
        st = load_state()
        if not _is_current_client(st):
            st = {}
        st.update({
            "schema_version": SCHEMA_VERSION,
            "issuer": _base(),
            "client_id": CLIENT_ID,
            "resource": RESOURCE,
            "scope": SCOPE,
            "redirect_uri": redirect_uri,
            "authorization_endpoint": authorization_endpoint(),
            "token_endpoint": token_endpoint(),
        })
        _store_tokens(st, data)
        st["authorized_at"] = int(time.time())
        save_state(st)
        return st


def _refresh_locked(st: dict) -> dict:
    """调用方已持 file_lock() 且已重读 st。刷新成功才原子写回。"""
    tokens = tokens_of(st)
    if not tokens.get("refresh_token"):
        raise OAuthError("没有 refresh_token，请先运行 oauth.py login")
    form = {
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
        "client_id": CLIENT_ID,
    }
    code, data = _http_json("POST", token_endpoint(), form=form)
    if code != 200 or not isinstance(data, dict) or not data.get("access_token"):
        raise OAuthError(f"refresh 失败：HTTP {code} {str(data)[:240]}")
    _store_tokens(st, data)
    save_state(st)
    return st


def refresh(st: Optional[dict] = None) -> dict:
    """强制刷新（跨进程锁内重读 → 刷新 → 原子写回）。"""
    with file_lock():
        cur = load_state()
        if not _is_current_client(cur):
            raise OAuthError("未登录（无当前 client 的 oauth.json），请先运行 oauth.py login")
        return _refresh_locked(cur)


def ensure_token(skew: int = 90) -> Optional[str]:
    """返回可用 access_token（必要时跨进程锁内刷新）。未登录/失败返回 None，不抛异常。"""
    try:
        st = load_state()
        if not _is_current_client(st):
            return None
        t = tokens_of(st)
        if _access_valid(t, skew):
            return t.get("access_token") or None
        if not t.get("refresh_token"):
            return None
        with file_lock():
            st = load_state()          # 获锁后重读：别的进程可能已刷新
            if not _is_current_client(st):
                return None
            t = tokens_of(st)
            if _access_valid(t, skew):
                return t.get("access_token") or None
            try:
                st = _refresh_locked(st)
            except Exception:
                return None
            return tokens_of(st).get("access_token") or None
    except Exception:
        return None


def is_logged_in() -> dict:
    """登录态摘要（不打印 token 明文）。

    1.8.1：access token 到期但仍有 refresh_token 时仍算**已登录**——
    `ensure_token()` 会在跨进程锁内自动刷新，两处口径必须一致；此前只看 expires_at，
    initialize 会误报 logged_in=false / auth_mode=none / search_ready=false，Agent 据此
    跳过检索与核验（实测 expires_in_seconds=-82、has_refresh=true 时复现）。
    """
    st = load_state()
    t = tokens_of(st)
    exp = int(t.get("expires_at") or 0)
    cur = _is_current_client(st)
    now = int(time.time())
    has_access = bool(cur and t.get("access_token"))
    has_refresh = bool(cur and t.get("refresh_token"))
    access_valid = has_access and exp > now
    return {
        "logged_in": has_access and (access_valid or has_refresh),
        "has_refresh": has_refresh,
        "access_expired": has_access and not access_valid,
        "expires_at": exp,
        "expires_in_seconds": exp - now if cur else 0,
        "client_id": st.get("client_id") if cur else CLIENT_ID,
        "scope": st.get("scope") if cur else SCOPE,
        "state_file": str(state_path()),
        "schema_version": st.get("schema_version") if cur else SCHEMA_VERSION,
    }


def logout() -> dict:
    """本地登出：锁内清 tokens，**不动 ~/.config/dknowc/api_key**（老用户回退仍可用）。"""
    with file_lock():
        st = load_state()
        if st:
            st.pop("tokens", None)
            st["logged_out_at"] = int(time.time())
            save_state(st)
    return {"logged_out": True, "state_file": str(state_path())}


# ── 登录（loopback 回调）────────────────────────────────────────────────
def login(open_browser: bool = True, timeout: int = TIMEOUT) -> dict:
    """起动态 loopback → 浏览器 authorize → PKCE 换票 → 写 oauth.json。

    动态端口：先 bind 127.0.0.1:0 得到实端口，redirect_uri 用这个实端口构造；
    authorize URL 与 token 换票使用**同一个** redirect_uri 字符串。
    """
    result: dict = {"code": None, "error": None}
    done = threading.Event()

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: D102
            pass

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != CALLBACK_PATH:
                self.send_response(404); self.end_headers(); return
            params = urllib.parse.parse_qs(parsed.query)
            got_state = (params.get("state") or [""])[0]
            code = (params.get("code") or [""])[0]
            err = (params.get("error") or [""])[0]
            desc = (params.get("error_description") or [""])[0]
            if err:
                result["error"] = err
                body = "已取消授权，可关闭此页面。"
            elif got_state != state:
                result["error"] = "state_mismatch"
                body = "state 校验失败（可能是过期/伪造回调），请重新登录。"
            elif not code:
                result["error"] = "missing_code"
                body = "未收到 code，请重新登录。"
            else:
                result["code"] = code
                body = "登录完成，可关闭此页面并回到对话。"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            html = ("<html><body><h3>深知可信知识服务 · OAuth</h3><p>" + body + "</p></body></html>")
            self.wfile.write(html.encode("utf-8"))
            done.set()

    server = HTTPServer(("127.0.0.1", 0), Callback)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}{CALLBACK_PATH}"
    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(32)
    attribution = _attribution_value()
    url = build_authorize_url(redirect_uri, state, challenge, attribution)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("请在浏览器中完成授权（深知可信知识服务 OAuth）：")
    print(url)
    if open_browser:
        print("即将打开浏览器授权页，请在页面上点「同意」。若浏览器没有自动打开，请复制上面的链接到浏览器打开。")
        try:
            opened = webbrowser.open(url)
            if not opened:
                print("未能自动打开浏览器：请复制上面的链接到浏览器打开；若无法完成授权，请重试 python3 scripts/oauth.py login。", file=sys.stderr)
        except Exception:
            print("自动打开浏览器失败：请复制上面的链接；若无法完成授权，请重试 python3 scripts/oauth.py login。", file=sys.stderr)
    else:
        print("未自动打开浏览器（--no-browser）：请复制上面的链接到浏览器打开；若无法完成授权，请重试 python3 scripts/oauth.py login。")
    try:
        if not done.wait(timeout):
            raise TimeoutError(f"等待浏览器授权超时（{timeout} 秒）。超时后需重新发起登录：python3 scripts/oauth.py login（旧授权链接已失效）；若无法完成授权，请重试 python3 scripts/oauth.py login。")
    finally:
        server.shutdown()
        server.server_close()
    if result["error"]:
        if result["error"] == "access_denied":
            raise OAuthDenied("用户已取消授权（access_denied）")
        raise OAuthError(f"授权未完成：{result['error']}")
    return exchange_code(redirect_uri, result["code"], verifier)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="深知可信知识服务 OAuth 登录（固定 Public Client，PKCE S256）")
    ap.add_argument("cmd", choices=["login", "status", "refresh", "logout"])
    ap.add_argument("--no-browser", action="store_true", help="login 不自动打开浏览器，只打印授权 URL")
    ap.add_argument("--timeout", type=int, default=TIMEOUT)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "status":
            print(json.dumps(is_logged_in(), ensure_ascii=False, indent=2)); return 0
        if args.cmd == "refresh":
            refresh()
            print(json.dumps(is_logged_in(), ensure_ascii=False, indent=2)); return 0
        if args.cmd == "logout":
            print(json.dumps(logout(), ensure_ascii=False)); return 0
        if args.cmd == "login":
            login(open_browser=not args.no_browser, timeout=args.timeout)
            print(json.dumps(is_logged_in(), ensure_ascii=False, indent=2)); return 0
    except OAuthDenied as exc:
        print(f"已取消：{exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
