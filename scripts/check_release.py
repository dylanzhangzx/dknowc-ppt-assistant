#!/usr/bin/env python3
"""深知可信PPT发布前检查。

阻止 API Key、真实配置和本地生成物进入 SkillHub 公开包。
针对本 Skill 的抽取结构适配：允许第三方声明文件（THIRD_PARTY_NOTICES.md、
LICENSE*.txt、NOTICE.md）与编译器数据文件；projects/ 与 official-docs/
工作区内只允许 .gitkeep 占位。
"""

import re
import sys
from pathlib import Path


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


SKILL_ROOT = Path(__file__).resolve().parent.parent
SKIP_PARTS = {".git", "__pycache__"}
WORKSPACE_DIR_NAMES = {"official-docs", "projects"}
ALLOWED_WORKSPACE_FILES = {".gitkeep"}
SKIP_FILES = {"CHANGE_log.md", "release_blocklist.txt", "THIRD_PARTY_NOTICES.md"}
BANNED_FILES = {
    "config.ini",
    "config.ini.example",
    "_meta.json",
    "environment_state.json",
}
# 第三方许可文件随包分发（MIT 合规要求），不视为违禁。
ALLOWED_LICENSE_NAMES = {"THIRD_PARTY_NOTICES.md", "NOTICE.md"}
ALLOWED_LICENSE_PREFIXES = ("LICENSE-",)
ALLOWED_DATA_SUFFIXES = {".json", ".xml", ".txt"}
BANNED_ARTIFACT_NAMES = {".DS_Store"}
BANNED_ARTIFACT_SUFFIXES = {".pyc", ".pyo", ".bak", ".orig", ".rej"}
# 开发期一次性补丁/临时脚本不得随包分发（2026-09-29 事故：_patch_rules_136.py
# 因补丁脚本异常退出、清理命令未执行而残留，被后续打包带进 zip）。
BANNED_DEV_SCRIPT_PREFIXES = ("_patch", "_tmp", "_scratch", "_wip")
BANNED_DEV_SCRIPT_SUFFIXES = ("_tmp.py", "_scratch.py", "_patch.py")
# 对内人名/内部称呼不随公开包分发（2026-11-25 审核整改：与同源产品检查口径一致）
BANNED_TERMS: tuple = (
    "徐剑军", "宋紫嫣", "周领权", "金帅澎", "侍纪伟", "李汉文", "曹余健", "惠晓东",
    "张子玄", "徐总", "Dylan",
)
SELF_FILE_NAME = "check_release.py"
ALLOWED_API_KEY_VALUES = {
    "",
    "your_api_key_here",
    "你的深知可信搜索 API Key",
    "你的深知搜索 API Key",
}
API_KEY_PATTERN = re.compile(r"(?im)^\s*api_key[^\S\r\n]*=[^\S\r\n]*([^\s#;]+)[^\S\r\n]*$")
SECRET_TOKEN_PATTERN = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")

# 注册通行码（1.7.0，对齐深知可信搜索 1.8.2）：平台按注册渠道下发的固定发码通行值，
# 只随请求头发送。发布检查实行登记制——只有这里登记过的通行码可以进包；
# 未登记的高熵长随机串（含字母+数字、长度 ≥40）一律拦下，防止凭据漏登记就带出包。
REGISTRATION_KEY_ALLOWED = {
    "So3EdPDJMf7z0MmH1zfvm6VDEQpR2EIRRsqqtnl866MrpVPl-Sj--g",
}
OPAQUE_TOKEN_PATTERN = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{40,}(?![A-Za-z0-9_-])")
# 已知非凭据的长字面量：字符表常量（如 RFC 3986 unreserved 字符集）
KNOWN_NON_SECRET_LITERALS = {
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
}
# 纯 base64 字符串字面量行（内嵌图像字节等数据，跨行拼接的分段也按整行识别）
BASE64_LITERAL_LINE = re.compile(r'^\s*"[A-Za-z0-9+/=]{30,}"\s*,?\s*$')


def _is_base64_data(token: str) -> bool:
    """标准 base64 且解码后几乎全部可打印 → 是内嵌数据（如样例报告的演示 ID）而非凭据。"""
    import base64
    if len(token) % 4 or not re.fullmatch(r"[A-Za-z0-9+/=]+", token):
        return False
    try:
        raw = base64.b64decode(token, validate=True)
    except Exception:
        return False
    if not raw:
        return False
    printable = sum(1 for b in raw if 32 <= b < 127 or b in (9, 10, 13))
    return printable / len(raw) >= 0.9


def _is_registered_passcode(token: str) -> bool:
    return token in REGISTRATION_KEY_ALLOWED


def _looks_like_secret_token(token: str, line: str = "", start: int = 0) -> bool:
    """高熵长串是否疑似凭据：必须同时含字母与数字且长度 ≥40（排除纯路径/长句子）。

    排除已登记的注册通行码与合法长字面量：字符表常量、纯十六进制摘要
    （SHA-256/commit）、base64 数据（PNG 字节、data URI、可解码的演示 ID）、
    base64 语境行、URL 查询参数里的资源 ID（如法规库 detail2.html?<id>）。
    """
    if _is_registered_passcode(token):
        return False
    prev = line[start - 1] if start > 0 else ""
    if prev in "?=/&" and ("http" in line or "url(" in line):
        return False  # URL 路径/查询参数里的资源标识，不是凭据
    clean = token.strip("-._~")
    if clean in KNOWN_NON_SECRET_LITERALS:
        return False
    if "base64" in line.lower() or token.startswith("iVBORw0KGgo"):
        return False
    if BASE64_LITERAL_LINE.match(line):
        return False
    if "+" in token or "/" in token or token.endswith("="):
        return False  # 标准 base64 字母表，属内嵌数据而非凭据
    if _is_base64_data(token):
        return False
    if re.fullmatch(r"[0-9a-fA-F]+", token):
        return False
    return bool(re.search(r"[A-Za-z]", token)) and bool(re.search(r"[0-9]", token))


def should_flag_api_key_value(value):
    clean = value.strip().strip('"').strip("'")
    if clean in ALLOWED_API_KEY_VALUES:
        return False
    if any(mark in clean for mark in ("(", ")", "[", "]", "{", "}", ".", ",")):
        return False
    return True


def _is_allowed_license_file(path: Path) -> bool:
    if path.name in ALLOWED_LICENSE_NAMES:
        return True
    return any(path.name.startswith(p) for p in ALLOWED_LICENSE_PREFIXES)


def main():
    findings = []
    for path in SKILL_ROOT.rglob("*"):
        rel = path.relative_to(SKILL_ROOT)
        parts = rel.parts
        if path.name in BANNED_ARTIFACT_NAMES or path.suffix in BANNED_ARTIFACT_SUFFIXES:
            findings.append(f"{rel}: 公开包不得包含本地产物")
            continue
        if any(part in SKIP_PARTS for part in parts):
            continue
        if path.is_file() and (
            path.name.lower().startswith(tuple(p.lower() for p in BANNED_DEV_SCRIPT_PREFIXES))
            or path.name.lower().endswith(BANNED_DEV_SCRIPT_SUFFIXES)
        ):
            findings.append(f"{rel}: 公开包不得包含开发期补丁/临时脚本")
            continue
        if path.is_file() and path.name in BANNED_FILES:
            findings.append(f"{rel}: 公开包不得包含真实配置文件")
            continue
        # 工作区目录只允许 .gitkeep（第三方许可文件除外）
        if path.is_file() and WORKSPACE_DIR_NAMES.intersection(parts):
            if path.name not in ALLOWED_WORKSPACE_FILES and not _is_allowed_license_file(path):
                findings.append(f"{rel}: 工作区目录内只允许 .gitkeep 占位，公开包不得包含工作区产物")
                continue
        if not path.is_file() or path.name in SKIP_FILES:
            continue
        license_exempt = _is_allowed_license_file(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            # 二进制数据文件（json/xml/txt 之外的图片等）跳过文本扫描
            if path.suffix.lower() not in ALLOWED_DATA_SUFFIXES:
                continue
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            # 检查器自身包含 BANNED_TERMS 名单，跳过自检避免误报
            if path.name != SELF_FILE_NAME:
                for term in BANNED_TERMS:
                    if term in line:
                        findings.append(f"{rel}:{line_number}: 发现内部人名/内部称呼「{term}」")
            for match in API_KEY_PATTERN.finditer(line):
                if should_flag_api_key_value(match.group(1)):
                    findings.append(f"{rel}:{line_number}: 发现非占位符 api_key")
            if SECRET_TOKEN_PATTERN.search(line):
                findings.append(f"{rel}:{line_number}: 发现疑似 API Key")
            for match in OPAQUE_TOKEN_PATTERN.finditer(line):
                # 第三方许可声明里的源码版本摘要（SHA-256/commit）不是凭据，跳过登记校验
                if license_exempt:
                    break
                if _looks_like_secret_token(match.group(0), line, match.start()):
                    findings.append(
                        f"{rel}:{line_number}: 发现未登记的高熵长随机串"
                        f"（如为注册通行码，请先在 REGISTRATION_KEY_ALLOWED 登记）")

    if findings:
        # 失败路径：明细与原因写 stderr，退出码 1（跨平台判据见 SKILL.md「命令约定（跨平台）」）
        print("发布检查失败：发现不应进入 SkillHub 公开包的内容", file=sys.stderr)
        print("\n".join(findings), file=sys.stderr)
        raise SystemExit(1)
    # 跨平台闸门标记：判据 = 退出码 0 且输出含 [GATE-PASS]（零输出≠通过）
    print("[GATE-PASS] check_release: 发布检查通过，未发现真实配置、API Key 或本地生成物")


if __name__ == "__main__":
    main()
