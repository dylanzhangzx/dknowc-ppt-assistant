#!/usr/bin/env python3
# 构建/发布检查工具，不随包分发（打包器已排除；仅用于本地发布前自检）。
"""深知可信PPT发布前检查。

阻止 API Key、真实配置和本地生成物进入 SkillHub 公开包。
针对本 Skill 的抽取结构适配：允许第三方声明文件（THIRD_PARTY_NOTICES.md、
LICENSE*.txt、NOTICE.md）与编译器数据文件；projects/ 与 official-docs/
工作区内只允许 .gitkeep 占位。
"""

import os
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
    "张子玄", "徐总", "Dylan", "李楠",
)
SELF_FILE_NAME = "check_release.py"
# 文件引用完整性红线（审核规则库 §4-C10，阻断级；2026-12-10 WorkBuddy 1.7.3 驳回根因）：
# 包里 .md 的 markdown 链接若指向包内不存在的文件，平台判「资产包缺少必需资源 / 内置文件缺失」。
# 本次事故：WB 精简裁掉 references/onboarding_scripts.md 与 search_intro.md，
# 但 references/initialization.md 仍有 4 处链接指向它们 → 驳回。此检查把该形态固化为发布检查项。
# 编号规则：提交方闸门的规则编号一律与审核规则库对齐（C10 已是本项正式编号；
# 今后新增检查项从 **C11 / C12 …** 顺延，不得自拟编号）。
MD_LINK_PATTERN = re.compile(r"\]\(([^)\s]+)\)")
MD_LINK_SKIP_PREFIXES = ("http://", "https://", "mailto:", "/", "#")
ALLOWED_API_KEY_VALUES = {
    "",
    "your_api_key_here",
    "你的深知可信搜索 API Key",
    "你的深知搜索 API Key",
}
API_KEY_PATTERN = re.compile(r"(?im)^\s*api_key[^\S\r\n]*=[^\S\r\n]*([^\s#;]+)[^\S\r\n]*$")
SECRET_TOKEN_PATTERN = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")

# SKILL.md frontmatter 结构红线（审核规则库 v1.7 §4-C6，阻断级；2026-12-10 事故教训）：
# 渠道包做 delta 时把一句「当前内核：1.0.6」插进了 frontmatter 第 2 行，本地 check_release、
# 母版批、渠道批三道都放过，最终由平台报 `failed to parse SKILL.md YAML frontmatter`。
# 故固化为发布检查项：真 YAML 解析 + 必填字段可读 + 第 2 行必须是 `key: value` 字段。
FRONTMATTER_REQUIRED_FIELDS = ("name", "description", "version")
FRONTMATTER_KEY_LINE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*\s*:")
FRONTMATTER_VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


def _parse_frontmatter(text: str, line_offset: int = 0):
    """解析 frontmatter：优先 PyYAML（真解析），无 PyYAML 时用严格纯标准库兜底。

    返回 (data, error)。errno None 表示解析成功且 data 是映射。
    """
    try:
        import yaml  # 可选依赖：装了就做真 YAML 解析
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            data = yaml.safe_load(text)
        except Exception as exc:
            return None, f"YAML 解析失败（{type(exc).__name__}）"
        if not isinstance(data, dict):
            return None, "frontmatter 不是 YAML 映射（解析结果不是对象）"
        return data, None
    data = {}
    current_key = None
    for line_number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[:1] in (" ", "\t"):
            if current_key is None:
                return None, f"第 {line_number + line_offset} 行缩进内容不属于任何字段"
            continue
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_.-]*)\s*:(.*)$", raw)
        if match is None:
            return None, f"第 {line_number + line_offset} 行不是合法的 `key: value` 顶层字段（疑似插入正文/说明段）"
        key, value = match.group(1), match.group(2).strip()
        current_key = key
        if not value:
            data[key] = {}
            continue
        if value[0] in "\"'":
            if len(value) < 2 or value[-1] != value[0]:
                return None, f"第 {line_number + line_offset} 行引号未闭合"
            data[key] = value[1:-1]
        else:
            data[key] = value
    return data, None


def check_skill_frontmatter(skill_md: Path, rel: Path) -> list:
    """校验 SKILL.md 的 YAML frontmatter 结构（§4-C6 阻断项）。返回问题清单。"""
    findings = []
    try:
        lines = skill_md.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError) as exc:
        return [f"{rel}: SKILL.md 无法按 UTF-8 读取（{type(exc).__name__}）"]
    if not lines or lines[0].strip() != "---":
        return [f"{rel}:1: SKILL.md 第 1 行必须是 frontmatter 起始 `---`"]
    try:
        close_index = lines.index("---", 1)
    except ValueError:
        return [f"{rel}: SKILL.md frontmatter 未闭合（缺第二道 `---`，平台会解析失败）"]
    second_line = lines[1].strip() if len(lines) > 1 else ""
    if not FRONTMATTER_KEY_LINE.match(second_line):
        findings.append(
            f"{rel}:2: frontmatter 第 2 行必须是 `key: value` 字段，实际是 {second_line[:60]!r}"
            "（把说明段/正文插进 frontmatter 会让平台 YAML 解析失败）")
    data, error = _parse_frontmatter("\n".join(lines[1:close_index]), line_offset=1)
    if error is not None:
        return findings + [f"{rel}: SKILL.md frontmatter {error}"]
    for field in FRONTMATTER_REQUIRED_FIELDS:
        value = data.get(field)
        if field == "version" and not value:
            metadata = data.get("metadata")
            if isinstance(metadata, dict):
                value = metadata.get("version")
        if not isinstance(value, str) or not value.strip():
            findings.append(f"{rel}: frontmatter 必填字段 `{field}` 缺失或不可读")
    version = data.get("version")
    if isinstance(version, str) and version.strip() and not FRONTMATTER_VERSION_RE.match(version.strip()):
        findings.append(
            f"{rel}: frontmatter `version` 不是可读的版本号：{version.strip()[:40]!r}")
    return findings


# 内部台账编号红线（2026-12-10，对齐深知税务助手同项口径）：DW-xxxx 属维护侧内部台账编号，
# 不得随公开包分发。今天三起同源事故——内核脚本注释编号、CSS 注释随渲染产物一起分发、
# SKILL.md 遗留编号（公文 3.9.17 因此被驳回）——故固化为发布检查项。
# 边界写法：**不能用 `\b`**——`\b` 在「数字与带圈号」之间没有边界（④ 在 Python 里属单词字符），
# 会漏过 `DW-xxxx④` 这类带圈号的编号（公文 3.9.17 被驳回的正是这一处）；
# 改用「左侧非字母数字 + 右侧非数字」的显式断言，普通形态与带圈号形态都能拦住。
# 注：注释里不写具体编号字面量，免得本文件自身被这条规则判为违规（本文件不进包，但仍照扫）。
INTERNAL_LEDGER_PATTERN = re.compile(r"(?<![A-Za-z0-9])DW-\d{4}(?!\d)")
# 只管会随包分发的文件：CHANGE_log.md（维护侧变更记录，构建器已排除）、tests/ 与
# official-docs/（不进包的工作区）里的编号是追溯依据，不在此项管辖范围；SKILL.md 必须扫。
LEDGER_EXEMPT_FILES = {"CHANGE_log.md"}
LEDGER_EXEMPT_PARTS = {"tests", "official-docs"}
# 根 README.md 同样不进包（打包器只排除**根目录**的 README，references/ 下的 README 进包、
# 仍受本项管辖），故对根 README 豁免——不让「不进包的文件」卡发布检查。
LEDGER_EXEMPT_REL_PATHS = {"README.md"}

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


def check_md_references(root: Path) -> list:
    """扫描全树 .md 的 markdown 链接，指向包内不存在文件即报（平台判「内置文件缺失」）。"""
    existing = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    findings = []
    for md in sorted(root.rglob("*.md")):
        if any(part in SKIP_PARTS for part in md.relative_to(root).parts):
            continue
        base = md.parent.relative_to(root)
        try:
            text = md.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in MD_LINK_PATTERN.finditer(line):
                target = match.group(1).split("#")[0].strip()
                if not target or target.startswith(MD_LINK_SKIP_PREFIXES):
                    continue
                resolved = os.path.normpath((base / target).as_posix())
                if resolved.startswith(".."):
                    continue
                if resolved not in existing:
                    findings.append(
                        f"{md.relative_to(root).as_posix()}:{lineno}: 悬空引用 {match.group(1)}"
                        "（目标不在包内，平台会判「资产包缺少必需资源」）")
    return findings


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
        if path.name == "SKILL.md":
            findings.extend(check_skill_frontmatter(path, rel))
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
            # 内部台账编号：只查会随包分发的文件（CHANGE_log/tests/official-docs 豁免）
            if (path.name not in LEDGER_EXEMPT_FILES
                    and rel.as_posix() not in LEDGER_EXEMPT_REL_PATHS
                    and not LEDGER_EXEMPT_PARTS.intersection(parts)):
                ledger_match = INTERNAL_LEDGER_PATTERN.search(line)
                if ledger_match:
                    findings.append(
                        f"{rel}:{line_number}: 内部台账编号 "
                        f"{ledger_match.group(0)} 不得进入公开包")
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

    findings.extend(check_md_references(SKILL_ROOT))

    if findings:
        # 失败路径：明细与原因写 stderr，退出码 1（跨平台判据见 SKILL.md「命令约定（跨平台）」）
        print("发布检查失败：发现不应进入 SkillHub 公开包的内容", file=sys.stderr)
        print("\n".join(findings), file=sys.stderr)
        raise SystemExit(1)
    # 跨平台闸门标记：判据 = 退出码 0 且输出含 [GATE-PASS]（零输出≠通过）
    print("[GATE-PASS] check_release: 发布检查通过，未发现真实配置、API Key 或本地生成物")


if __name__ == "__main__":
    main()
