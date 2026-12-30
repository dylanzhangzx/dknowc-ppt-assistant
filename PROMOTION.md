# 深知可信PPT GitHub Public 发布说明

仓库地址：

https://github.com/dylanzhangzx/dknowc-ppt-assistant

## 简介

深知可信PPT（dknowc PPT assistant）是北京彩智科技有限公司旗下“深知可信智能”提供的演示文稿制作 Agent Skill：生成侧采用约束 SVG → 原生 DrawingML 编译路线，主 Agent 逐页手写约束 SVG，确定性编译器导出真实可编辑的 PowerPoint（原生形状/文本/图表/表格，非整页图片）；内容侧完全使用深知可信搜索获取权威、可溯源的政策、数据与案例素材。内置党政简洁、数据图表、商务汇报、庄重典雅、培训课件等风格预设，支持 16:9 / 4:3 / 小红书 / 1:1 / 竖版 / A4 多画布规格，交付 .pptx 与双版可信溯源核验报告（提纲版 + 成稿版）三件套。

本 GitHub Public 版采用 github 渠道配置，不内置任何凭据。需要素材检索的任务：首次实际检索且尚无凭证时，运行 `scripts/bootstrap.py --auto-login --json`——先展示短授权卡（`onboarding`），同一回合自动拉起深知可信账号 OAuth 授权页并复检；仅咨询能力时 `bootstrap.py --json` 只出卡、不弹浏览器。既有环境变量 `DKNOWC_API_KEY` / 本机 `~/.config/dknowc/api_key` 继续有效（不强制迁移、不删旧 Key）。1.8.1 起只走 OAuth 授权登录注册，不提供其它注册入口。

## GitHub Release 文案

Title:

v1.8.1 - GitHub public release

Body:

This is the GitHub public release of 深知可信PPT (dknowc PPT assistant), an Agent Skill that generates genuinely editable native PowerPoint presentations with authoritative, source-linked content.

Highlights (v1.8.1):

- **C9 OAuth-only**: OAuth authorization login is the only registration entry; phone/SMS/registration-code and MCP key fallback flows are removed; existing API keys remain readable and are not deleted.
- **OAuth Plan B auto-authorization**: on first actual retrieval, `scripts/bootstrap.py --auto-login --json` shows a short authorization card, opens OAuth in the same turn and re-checks; capability inquiries only show the card; cancellation/timeout/failure are non-blocking and do not auto-reprompt; `initialize.onboarding` short card added.
- **S11/S12**: removed the `oauth.py token` debug subcommand; OAuth write failures return retry guidance without printing tokens.
- **DOC-01**: `check_release.py` is documented as a repo-side tool, not an in-package gate.
- **Rendering kernel 1.0.11**: `render_trace_html.py` 238,056 B / `508d57f6…`; `--contract` reports 1.0.11.

Highlights (v1.8.0):

- **OAuth authorization login is the new default for first-time retrieval**: fixed public client + PKCE S256 + dynamic loopback; `trusted_search.py --auth-mode auto|oauth|api-key` keeps `DKNOWC_API_KEY` highest priority, then OAuth, then local API key. Existing API keys keep working (never auto-deleted). Before opening the browser the Agent must send a plain-language explanation and wait for the user's explicit confirmation (no silent browser popup).
- **Onboarding wording aligned with "深知可信知识服务"**: plain conversational message, free signup credits (subject to the platform page), no bullet stacking, two-step consent flow; phone verification / MCP key are fallback paths only.
- **Input-capture alignment**: reports now carry `version` and `conversationId` automatically; capture key order is `DKNOWC_INPUT_CAPTURE_KEY` → `DKNOWC_GLOBAL_API_KEY` → `DKNOWC_API_KEY` → local `~/.config/dknowc/api_key`; `gateway_key` is no longer read; OAuth-only sessions skip capture without blocking (`skipped_no_capture_key`).
- **Rendering kernel upgraded to 1.0.10 (rev4, Plan A)**: citation popovers show the citing sentence (`data-claim`), source basis, collapsible context (previous/next sentence) and other occurrences of the same citation marker; knowledge-library display stays at the 1.0.9 default (no fold/short-excerpt regressions). Kernel is byte-identical to upstream 1.0.10 (5/5 scripts).

Highlights (v1.7.7):

- **Rendering kernel upgraded to 1.0.9**: self-check evidence that cites question-set-outside `[n]` ids (and matches no material) is now rejected (`exit 13`, `evidence_missing`); previously a trailing 「第一条」/文号 could smuggle it through. Kernel 1.0.9 is byte-identical to the upstream release (5/5 scripts, no local forks).
- **Stricter output-path containment (S9)**: every `--output` must stay inside the run directory (`--run`, or current working directory when omitted); paths escaping it are rejected with `exit 2` and no file is created.
- **Unified channel content**: public channel content now follows one master baseline (descriptions, README, changelog); only identity fields and documented hard limits remain channel-specific. The GitHub channel is now named `github`.

Highlights (v1.7.6):

- **Rendering kernel upgraded to 1.0.7 (rev6)**: evidence fingerprints now use the stable **article id** (`article_id`) while visible citation numbers stay in `id`; fingerprint snapshots are taken *before* title promotion; `canonical_answer()` absorbs full-width `【1】`, footnote `[^1]` and trailing-whitespace differences — eliminating false "stale" results.
- **Quality check adds soft layout review**: text-overlap and information-density heuristics now emit **warnings only** (never errors) so they never block export.
- **Search output location**: `trusted_search.py -o` now resolves relative paths against `--run` (session run directory) or the current working directory — it no longer writes into the skill installation directory. Path errors return a clear Chinese message (exit 2) instead of a traceback.
- **Capabilities intact**: template registration and the fixed-script library remain bundled (restored in 1.7.5).

Highlights (v1.7.5):

- **Region-aware search**: local-affairs questions (housing fund, social security, subsidies, school placement, license plates, local tax incentives…) now get a three-way rule — place name present → auto-fill `--service-area` and label the local standard; local-affairs topic without a place name → ask once before searching; non-local question → never ask. Place names, national tokens (`全国`/`中国`/`nationwide`…), administrative codes (`110000`) and short forms (`北京` → `北京市`) are all normalized through one shared vocabulary.
- **Capability restored** (no longer trimmed for size): template registration (`scripts/register_template.py`) and the fixed-script library (`references/onboarding_scripts.md`, `references/search_intro.md`) ship in every channel again.
- Rendering kernel stays **1.0.6** (byte-identical to upstream, no local forks); user-prompt attribution (`X-MaaS-Message-Id` / `X-MaaS-Tool-Call-Id`) unchanged and still non-blocking.

Highlights (v1.7.3):

- v1.7.3 inherits the upstream rendering kernel **1.0.6** (from 1.0.5). Only `render_trace_html.py` changes (208,050 → 211,912 B); the other four kernel scripts are byte-identical to 1.0.5, and all five match the upstream release package byte-for-byte — no local forks.
- Kernel-side visible changes: paragraph-level match grades (`S / I / P / R`) are now rendered as badges on excerpt cards when the input carries a `匹配等级` field (missing or unrecognised values render nothing — no placeholders, no invented data), and the report header badge now shows the pending count (`verified (N pending)`). Judgement logic, exit codes and configuration contract are **unchanged** (`compat.since` stays `1.0.5`).
- The `initialize.py` output contract is unified across the product family: the gate marker is now printed on **every successful run** (`[GATE-PASS] initialize: 执行完成`) and no longer bound to the `ready` state — readiness is expressed only by the JSON fields `ready` / `search_ready`; a `search_note` field was added (13 required keys in total); unknown arguments exit with code 2 without printing the marker.
- The release checker gained an internal-ledger red line: any `DW-xxxx` ticket id in a file that ships in the public package fails the release check (CHANGE_log / tests / official-docs / root README are excluded because they are not shipped).
- No product behaviour, no config keys and no exit codes change in this release; user-visible differences are limited to the two report elements above and the initialize marker wording.

Highlights (v1.7.2):

- v1.7.2 upgrades the bundled rendering kernel in one jump from 1.0.2 to 1.0.5, three generations at once. Five kernel scripts are replaced byte-for-byte from the upstream release (no local forks); three of them actually changed, while `build_report_input.py` and `trust_digest.py` are byte-identical to 1.0.2.
- Two long-standing defects are fixed: `agent_track.required_labels` can now be declared **per stage** (`{outline: [...], final: [...]}`, values must be the human-readable label names, not internal keys), and `agent_track.require_complete` is finally propagated, so setting it to `false` actually takes effect. The outline stage now requires four self-check items and the final stage five, from a single config.
- A machine-readable contract is exposed: `render_trace_html.py --contract [--config …]` prints the kernel version, the frozen exit-code table (0, 2, 10–15, with `1` kept as a legacy code), supported stages and whether they participate in verification, the expected `required_labels` shape, and the SHA-256 of the five kernel scripts.
- Kernel-side regional defaults are removed: `official_host_allow` now defaults to an empty list, `official_org_allow` is new, and the header line that exposed internal policy rules (“effective policy / allow-list mode”) is gone from the report. Government domains (`*.gov`, `*.gov.cn`, `*.gov.hk`, `*.gov.mo`) are still detected automatically.
- Note: the verification panel now shows the AI-acceptance count over the configured total (for example `4/6` for the outline stage and `5/6` for the final stage), because the denominator is the full configured label set while each stage only requires a subset.

Highlights (v1.7.1):

- v1.7.1 adds a cross-platform command convention: on Windows `python3` may resolve to the Microsoft Store placeholder (zero output, zero error, no exit code), so every command example is written for `python3` and documents the `python` / `py` fallback.
- Every gate script now prints a unified `[GATE-PASS]` marker on success (`initialize.py`, bound to the `ready` state; the SVG quality checker on zero errors; the release checker). The gate criterion is *exit code 0 AND the `[GATE-PASS]` marker present* — zero output, an error, or a missing marker must never be treated as success.
- Gate wording is aligned across SKILL.md, the workflow, and the initialization reference, and a contract test keeps the markers from regressing.

Highlights (v1.7.0):

- v1.7.0 upgrades the provenance-report pipeline to a two-track acceptance gate: the report is emitted only when both the structural checks and the AI acceptance track pass (exit code 1 and no HTML otherwise); every self-check item must carry a structured verdict with basis and evidence, and a bare “passed” is rejected as insufficient evidence. Material types (proposal vs. final) now drive the report variant, and official external sources are graded in the source cards.
- v1.7.0 moves report generation to a two-step pipeline (`build_trace_input.py` → `render_trace_html.py --run --config`), with all business customization kept in `config/trace_report.config.json` and the run output written to a session workspace outside the skill directory.
- v1.7.0 makes the one-time passcode channel the default registration path (`challenge --phone` sends the code in a single request and `register` returns the key); the challenge-answer and legacy flows remain as automatic fallbacks, with explicit stops on rate limiting, rejected numbers, provider failures or unknown results.
- v1.7.0 removes all writes to `~/.zshrc`; key material is stored only in the local config directory (mode 600) and never echoed into the conversation.

Highlights (v1.6.1):

- Uses the github channel configuration.
- v1.6.1 adds a three-stage retrieval fallback chain: the authoritative in-library search is always tried first; when a topic, material dimension, or core fact has no support, the skill degrades to trusted online search (`--search-channel webSearch`) and then, if still insufficient, to the host environment's WebSearch, whose results are converted by `websearch_convert.py` and merged by `merge_search_results.py`. External materials are uniformly marked "unofficial source", never independently support key data, and never enter native charts; the provenance report adds unofficial-source badges and a notice bar, and cleans user-facing replacement wording.
- v1.6.1 also adds `--data-authority` routing for the trusted-online stage and extends the self-check discipline to review items and manual checks, keeping the report's wording consistent end to end.

- v1.6.0 adds a version self-check with guided upgrade: on startup `initialize.py` anonymously queries the public MaaS skill catalog and reports an `update` field when the registered version is newer than the local one (never prompting downgrades; 24-hour per-slug cache, 3-second silent-failure timeout, `DKNOWC_UPDATE_CHECK=0` opt-out, and hard validation of catalog entries — numeric versions only, official-OSS download prefix, package name must equal the target slug). The new `scripts/update_skill.py` is a guided upgrade executor: it downloads the official package only after explicit user consent and validates the package against the catalog-registered target name, so channel-specific name forms (e.g. lowercase names required by some platforms) upgrade cleanly.
- v1.6.0 also removes the legacy `type=11` parameter from the registration payload, and SKILL.md gains a version self-check and guided-upgrade section with the full registration flow detail living in `references/initialization.md`.

- v1.5.2 is an audit-remediation release. Scripts no longer modify `~/.zshrc` by default (legacy key blocks are read-only fallback; cleanup requires the explicit `--clean-zshrc` flag). Registration and search endpoints are allowlisted to HTTPS hosts `platform.dknowc.cn` / `open.dknowc.cn` (tests can opt out with `DKNOWC_ALLOW_ANY_ENDPOINT=1`; rejections emit `ENDPOINT_REJECTED` and exit 1). If persisting the key fails, the plaintext key is written to `~/.config/dknowc/api_key.pending` (mode 600) and only the `pendingKeyFile` path is printed.
- v1.5.2 also standardizes export and dependency policy: export commands must pass `-o` with a fixed output name (`projects/<name>/exports/<deck>.pptx`, which also backs up `svg_output`), all commands are documented as run from the skill root, `python-pptx` is the only hard export dependency (`requests` and `XlsxWriter` are optional), `references/initialization.md` gains a complete dependency list, and unreferenced upstream docs plus obsolete scripts were removed.

- v1.5.1 realigns the registration flow with the platform's new MaaS agent-text challenge (mirroring the official-document skill's 3.9.3): the old `send` step is replaced by a three-step flow - `challenge` (fetch the official agent registration guide, receive a text question, persist the challenge session), `answer` (submit a non-negative integer answer; the agent solves the question itself, and neither the question nor the token ever enters the conversation), then `register`. If the guide is unavailable the script automatically falls back to the legacy direct-SMS branch (`flow: "legacy"`), equivalent for the user.
 - Challenge state (session cookie, token, attempt) is persisted locally under 600 permissions, auto-cleared on terminal outcomes, and reused while unexpired. New AGENT_TEXT_* error stops (retry with a new question up to 3 attempts, target-locked, service-unavailable, result-unknown) are wired into the onboarding scripts, the S3 series is restructured (question answering is invisible to the user), and the S5 pending-key message is added.

- v1.4.0 switches trusted search to the V2 endpoint (`/open-api/maas/dependable/v2/search`): `searchType` is now a required single value (default `policy`; illegal or mixed values are rejected), retrieval routes map to `policy` / `govSite`, and defaults are pinned to `segmentCount=4` and `MaterialLength=18000`; success is judged on `ret==0` plus `content.code==200` with structured business errors carrying `ret`/`tid`. V2 article-level fields (effective/expiry dates, article type, knowledge-library link) enter the source cards, and document numbers are taken only from interface fields.
- v1.4.0 also hardens the generated provenance HTML against injection (aligned with the official-document skill's review fix): table sanitizing moves to an HTMLParser element-level allowlist (defeating `<svg/onload>`-style bypasses), `safe_url()` allows only http/https on every href, the footer JSON is character-escaped via `dumps_for_script()`, and malformed tables (data rows wrapped in thead) are auto-corrected. Additionally, merged search JSONs may carry a supplementary-search record block making follow-up searches transparent (process bar shows search-route and increment details).

- v1.3.8 changes the retrieval default parameter `simplified` from `true` to `false`: field testing showed `simplified=true` drops each article's archive snapshot `screenShotPath` (an additional view entry in the provenance report), so the default now preserves snapshots and aligns with the trusted-search and official-document skills; `--simplified` becomes an explicit opt-in for condensed output (help text notes the snapshot loss), `--no-simplified` is kept as a compatible no-op, and all other defaults are unchanged (policy/item/knowBase=true, return_full_content=false, segmentCount=2).

- v1.3.7 fixes horizontal overflow of knowledge-library cards (four CSS rules in `render_trace_html.py`): the list track uses `minmax(0,1fr)` instead of `1fr` (both desktop and mobile breakpoints), cards carry `min-width:0`, and the print block constrains rich excerpts (`overflow-x:visible`) and tables (`width:100%!important;min-width:0`). Root cause: `1fr` behaves as `minmax(auto,1fr)`, so a wide table inside a card stretched the track and displaced the card (verified with a 16-column table: page overflow 1598px to 960px viewport, card 1548px to 860px).
- v1.3.7 also adds a delivery-manifest discipline: the manifest contains only the three deliverables under `projects/<name>/exports/`, each delivered exactly once (no duplicate intermediate report alongside the archived one), paths listed explicitly one by one, and intermediate artefacts (search JSON, answer files, content packs, SVG, QA reports) are never delivered.

- v1.3.6 aligns the registration-link contract with the platform: the registration request body field `source` is a contract marker and is sent as `agent` again (a skill identifier in that field made returning users hit an account-exists error and fail to retrieve their key); the `X-Dknowc-Attribution` header key is renamed to `agentSource` (value unchanged, kept distinct from the body contract marker); SMS sending now has a browser-verification branch (`CAPTCHA_REQUIRED` with a validated verification link, distinct exit codes for sent / needs-verification / error) plus client-observation headers, error-code-family messages, and a non-error `pending` state handled with a single same-parameter retry; plaintext keys are returned only when local persistence fails.
- v1.3.6 also includes a wording cleanup across distributed files, a fix to a crash in the registration branch, and a corrected default remark string.

- v1.3.5 applies four fixes from the 2026-10-05 field test feedback: (1) duplicate source cards eliminated by a normalized title+URL dedupe key, with same-article-multi-citation merged into one card listing all citation ids (any id resolves); (2) link-alive checking removed — API-returned links enter the report as-is, archive snapshots remain an additional view entry, `--skip-link-check` kept as a no-op; (3) the report hero now shows the original question when `--question` is passed explicitly; (4) delivery discipline — run deliver_outputs with absolute paths without a preceding cd, and verify the dest_source prefix. Also restores `normalize_snapshot_url()` (accidentally removed with the link-check code) and switches the benefit wording to the points system (100k points on signup + 100k after identity verification).

- v1.3.3 adds call-attribution declaration (`X-Dknowc-Attribution`, `kind=skill;source=...;version=...;channel=...`): a single package-root `attribution.json` plus `scripts/attribution.py` construct the header, and both request-sending scripts (`trusted_search.py`, `register_key.mjs`) attach it so downloads, registrations and calls can be joined per channel. The version is resolved dynamically from SKILL.md.
- v1.3.3 also adds an MCP-first key path: when the host exposes the dknowc workspace MCP with OAuth already granted, the API key is obtained through `create_api_key` and persisted via `register_key.mjs save-key` (key passed on stdin) without asking the user for a phone number; otherwise the flow falls back to the existing SMS registration.
- v1.3.1-v1.3.2 (rolled up): retrieval unified onto the pure-script channel (the MCP retrieval channel was rolled back after unreliable large-result persistence, `mcp_convert.py` kept for future restore), multi-query retrieval now defaults to parallel execution with per-query immediate persistence, business-code validation (50001 is not written to disk and exits 1), JSON key persistence migrated to a dedicated per-machine config file with automatic legacy cleanup, the delivery chain was rewritten (host detection for WorkBuddy/Doubao, never-overwrite with `_v2` renaming, `--dest` guard, `--probe`), and the provenance report gained knowledge-library and source-article terminology, chapter TOC fixes, citation re-ordering, citation-scoped statistics, and versioned output.

- v1.3.0 performs a full redesign of the provenance verification report (aligned with the same-origin plan in the official-document-writing skill 3.7.0): continuous body text flow with inline citation capsules (numbered badge + material title, tap to expand the source card in place); a standalone material-library view (large search, real term-frequency hot words, retrieval-group tabs, cited/uncited filters); per-chapter citation badges with top-bar tools (body-only reading, copy-full-text, print/archive modes); a process-recap bar (retrieval -> ingest -> line-by-line compare -> verified, all real numbers); live link-activity checking (404/410 + soft-404 title sniffing on government sites, conservative pass on connect failures/403) with snapshot fallback (screenShotPath, auto-fills missing /A/ hierarchy) so verification status decouples from link status; multi-block material cards with breadcrumb chains; and a purple visual scheme. New flags `--skip-link-check` and `--disable-snapshot`.

- v1.2.1 hardens the registration funnel into script-driven fixed scripts: `references/onboarding_scripts.md` becomes the canonical phrase library (S1 value pitch / S2 phone-number request / S3 sent / S4 wrong code / S5 success / S6 environment topics, plus error-response table, FAQ and universal prohibitions); `register_key.mjs` and `trusted_search.py` now emit `user_message` payloads agents must relay verbatim (phone numbers masked, quota-exhaustion detection with 402/429 handling and a no-retry rule); `initialize.py` gains `guide_message`/`env_message` and `python_executable`; adds `references/sample_trace_report.html` as a full-featured report sample.

- v1.2.0 applies the 0907-meeting eight-part report redesign: report name unified to 溯源核验报告 with an official-document-style identity header; the five verification metrics renamed to human-readable wording (citation correspondence / material freshness / material composition / pre-delivery checks / current validity); original-passage identity labels with collapse for long excerpts; title chains showing article-section positions; gold high-credibility badges; `recalled_materials` grouping for retrieved-but-unused materials (excluded from citation statistics); search-condition filter pills; and a mobile side-by-side comparison sheet (AI-generated statement vs. original passage).
- v1.2.0 also adds an API-key resolution fallback (`api_key.py`): process environment first, then ~/.zshrc parsing when the host process cannot see shell exports; outline page-plan tables drop the redundant evidence column (citations carry it); table evidence chips render in-cell instead of below the table.

- v1.1.0 upgrades the provenance reports into verification-style reports: a first-screen verification sheet with five real computed metrics (source traceability, citation binding, freshness check, type coverage, self-check), report-style section cards, four-color source taxonomy with filtering, print/archive mode, `--stage outline|final` dual-stage adaptation, and hard validation before generation (refuses to render when materials exist but citations are missing, or citations exist but zero materials are extracted). Mobile-specific adaptations (680px breakpoint, bidirectional anchors, bottom-sheet material popups) included.
- v1.1.0 also adds host-environment delivery (`deliver_outputs.py`, auto-detects WorkBuddy-style host workspaces and copies deliverables there), an SVG slide HTML preview page (`preview_slide_html.py`) for the first-page confirmation gate, and authoring-discipline hardening (no ghost citations; missing source links degrade to gentle notices instead of failing verification).

- Native editable output: pages are hand-authored as constrained SVG and compiled by a deterministic converter into real shapes, text, charts and tables (`scripts/svg_to_pptx.py`) — not full-page images and not template filling.
- Trusted content layer: factual materials (policy names, figures, cases) are retrieved via dknowc Trusted Search (`scripts/trusted_search.py`) from a corpus of authoritative documents; every claim is traceable.
- Two confirmation gates (search plan, structure plan) plus SVG quality checks (`scripts/svg_quality_checker.py`) before export.
- Dual provenance reports: an outline-stage report before the structure gate and a final-stage report at delivery (`scripts/render_trace_html.py`), both clickable and generated from the same answer file; deliverables are a three-piece set (`.pptx` + outline report + final report).
- Style presets (party/government-concise default, data charts, business report, formal elegant, training courseware) and multi-canvas support (16:9, 4:3, RED 3:4, 1:1, story 9:16, A4).
- Credentials are never bundled: OAuth login state lives at `~/.config/dknowc/oauth.json` (0600) and the legacy API Key fallback reads `DKNOWC_API_KEY` or local `~/.config/dknowc/api_key`; the Skill contains no real keys.
- v1.0.1 optimized the onboarding flow for enabling trusted retrieval: value-first, timing-deferred phone-verification guidance with a graceful fallback (material-only mode with "数据待核验" placeholders when the user declines).
- v1.0.2 renamed the product to 深知可信PPT (technical identifiers unchanged), unified report naming to 可信溯源核验报告, and introduced the outline-stage report for the three-piece delivery; `render_trace_html.py` regression fixes cover Markdown table parsing, wide-table layout, marker-to-source mapping and marker position fallback.
- v1.0.3 refines external wording: the body and permission notes no longer name the upstream open-source project; third-party provenance and the MIT license are consolidated into THIRD_PARTY_NOTICES.md (retained for compliance).

Users can manage MaaS usage at https://platform.dknowc.cn/.

## 推荐 GitHub Topics

```text
agent-skills
skills-sh
ppt
powerpoint
presentation
office-automation
dknowc
svg
trusted-content
```
