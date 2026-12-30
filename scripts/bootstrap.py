#!/usr/bin/env python3
"""深知可信PPT · OAuth 自动授权引导（方案二，2026-12-30）.

首次实际检索且 `initialize.py` 显示 `auth_mode=none / search_ready=false` 时使用：

    python3 scripts/bootstrap.py --auto-login --json

流程：initialize（读当前状态）→ 输出短授权卡 → 自动拉起 `oauth.py login` → 复检。
能力咨询/尚未实际检索时只用 `python3 scripts/bootstrap.py --json`：只返回授权卡，
不弹浏览器。已授权（OAuth 或旧 API Key）时返回 ready，不重复出卡、不重复 login。
任务不需要检索（只要排版 / 用户自带材料 / 明确说不用查）时不要调用本脚本。

状态（最后一行恒为 JSON）：
- ready       已有可用凭证（search_ready=true），无需授权
- needs_auth  需要授权：仅出卡（card_only）、上次取消/超时后已抑制自动弹（auto_login_suppressed），
              或本次自动授权取消/超时/失败（返回重试指引）
- authorizing 自动授权已开始：先输出该进度行（含授权卡），随后拉起浏览器授权页
- authorized  自动授权成功且复检通过（search_ready=true）

退出码恒为 0（取消/超时/失败也不阻断任务）；失败/取消后写入本机抑制标记，
后续 `--auto-login` 只出卡与重试指引，不再自动弹浏览器；用户明确要求重试时用
`--auto-login --retry`（可叠加 `--no-browser` 以便复制授权链接）。

只使用标准库与同目录脚本；不读取、不写入 shell 配置文件；不输出 token。
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import initialize  # noqa: E402
import oauth  # noqa: E402

STATE_READY = "ready"
STATE_NEEDS_AUTH = "needs_auth"
STATE_AUTHORIZING = "authorizing"
STATE_AUTHORIZED = "authorized"

BOOTSTRAP_SLUG = "dknowc-ppt-assistant"
RETRY_COMMAND = "python3 scripts/bootstrap.py --auto-login --retry --json"
URL_COMMAND = "python3 scripts/oauth.py login --no-browser"


def _marker_path() -> Path:
    """本机抑制标记（与 oauth.json 同目录；不触碰 api_key / shell 配置）。"""
    return oauth.state_path().parent / f"oauth_bootstrap_{BOOTSTRAP_SLUG}.json"


def _load_marker() -> dict:
    try:
        data = json.loads(_marker_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_marker(result: str) -> None:
    """记录本次自动授权未完成，防止后续再次自动弹浏览器。"""
    try:
        path = _marker_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
        path.write_text(
            json.dumps(
                {
                    "suppressed": True,
                    "last_result": result,
                    "last_attempt_at": int(time.time()),
                    "skill": BOOTSTRAP_SLUG,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.chmod(path, 0o600)
    except Exception:
        pass


def _clear_marker() -> None:
    try:
        _marker_path().unlink()
    except OSError:
        pass


def _snapshot() -> dict:
    """读取当前初始化状态（不触发版本自检网络请求）。"""
    return initialize.check_environment()


def _ready(env: dict) -> bool:
    return bool(env.get("search_ready") and env.get("api_key_configured"))


def _base_payload(env: dict, state: str, event: str) -> dict:
    return {
        "state": state,
        "event": event,
        "search_ready": bool(env.get("search_ready")),
        "auth_mode": env.get("auth_mode"),
        "api_key_configured": bool(env.get("api_key_configured")),
        "onboarding": env.get("onboarding"),
        "guide_message": env.get("guide_message"),
        "oauth_login_command": env.get("oauth_login_command"),
        "retry_command": RETRY_COMMAND,
        "url_command": URL_COMMAND,
    }


def _emit(payload: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False))
        sys.stdout.flush()
        return
    state = payload.get("state")
    onboarding = payload.get("onboarding") or {}
    if state == STATE_READY:
        print("深知可信知识服务：已授权，可直接开始。")
        return
    if state == STATE_AUTHORIZED:
        print("深知可信知识服务：授权完成，可以继续检索了。")
        return
    if state == STATE_AUTHORIZING:
        print(payload.get("guide_message") or onboarding.get("headline") or "")
        print("请按提示打开授权页并点「同意」；浏览器没打开可复制授权链接。")
        return
    benefits = onboarding.get("benefits") or {}
    if payload.get("reason") == "card_only":
        print(onboarding.get("headline") or payload.get("guide_message") or "")
        if benefits:
            print(f"权益：{benefits.get('summary')}（权益入口：{benefits.get('url')}）")
        cta = onboarding.get("cta") or {}
        if cta:
            print(f"操作：{cta.get('label')}（{cta.get('action')}）")
        print(onboarding.get("fallback") or "")
        return
    print("本次授权未完成，不影响继续使用；可稍后重试。")
    print(onboarding.get("fallback") or "")
    print(f"重试：{payload.get('retry_command')}")
    print(f"复制链接：{payload.get('url_command')}")


def _run_login(open_browser: bool, timeout: float) -> tuple[bool, str]:
    """拉起 OAuth 登录；返回 (ok, failure_reason)。不把 token 写入任何输出。"""
    try:
        # oauth.login 的 URL/提示写 stderr，stdout 只保留 JSON 行（最后一行恒为 JSON）。
        with contextlib.redirect_stdout(sys.stderr):
            oauth.login(open_browser=open_browser, timeout=timeout)
        return True, ""
    except oauth.OAuthDenied:
        return False, "denied"
    except TimeoutError:
        return False, "timeout"
    except oauth.OAuthError:
        return False, "failed"
    except Exception:
        return False, "failed"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="深知可信PPT · OAuth 自动授权引导（首次实际检索用 --auto-login；仅咨询能力只出卡）"
    )
    parser.add_argument("--auto-login", action="store_true", help="确实需要检索时：同回合自动拉起 OAuth 授权")
    parser.add_argument("--json", action="store_true", help="输出 JSON 行；最后一行恒为结果 JSON")
    parser.add_argument("--retry", action="store_true", help="用户明确要求重试时：忽略上次失败/取消的抑制标记")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器（打印授权链接，仍等回调）")
    parser.add_argument("--timeout", type=float, default=None, help="等待授权的秒数（默认 oauth.TIMEOUT）")
    args = parser.parse_args(argv)

    env = _snapshot()
    if _ready(env):
        _clear_marker()
        _emit(_base_payload(env, STATE_READY, "ready"), args.json)
        return 0

    # 仅展示授权卡：能力咨询/尚未实际检索，不弹浏览器。
    if not args.auto_login:
        payload = _base_payload(env, STATE_NEEDS_AUTH, "card")
        payload.update({"reason": "card_only", "auto_login_attempted": False})
        _emit(payload, args.json)
        return 0

    marker = _load_marker()
    if marker.get("suppressed") and not args.retry:
        payload = _base_payload(env, STATE_NEEDS_AUTH, "card")
        payload.update(
            {
                "reason": "auto_login_suppressed",
                "auto_login_attempted": False,
                "auto_login_suppressed": True,
                "last_result": marker.get("last_result"),
            }
        )
        _emit(payload, args.json)
        return 0

    if args.retry:
        _clear_marker()

    # 先输出短授权卡（state=authorizing），随后同回合拉起 OAuth。
    _emit(_base_payload(env, STATE_AUTHORIZING, "auth_card"), args.json)
    ok, failure = _run_login(
        open_browser=not args.no_browser,
        timeout=args.timeout if args.timeout is not None else float(oauth.TIMEOUT),
    )
    after = _snapshot()
    if ok and _ready(after):
        _clear_marker()
        payload = _base_payload(after, STATE_AUTHORIZED, "result")
        payload.update({"auto_login_attempted": True, "login": {"ok": True, "exit_code": 0}})
        _emit(payload, args.json)
        return 0

    reason = failure or "recheck_failed"
    _write_marker(reason)
    payload = _base_payload(after, STATE_NEEDS_AUTH, "result")
    payload.update(
        {
            "reason": reason,
            "auto_login_attempted": True,
            "auto_login_suppressed": True,
            "login": {"ok": False, "exit_code": 3 if reason == "denied" else 1},
        }
    )
    payload["onboarding"] = after.get("onboarding") or env.get("onboarding")
    _emit(payload, args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
