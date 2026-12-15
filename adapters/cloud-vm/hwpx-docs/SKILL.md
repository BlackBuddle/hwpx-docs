---
name: hwpx-docs
description: Make, read, edit, fill, check, and preview HWPX (OWPML, KS X 6101) and HWP (HWP 5.0) documents for Hancom Office Hangul without installing Hangul — built for Linux/Cloud VM agents (Meta Muse, Claude Duet, Pickle). Use for 한글 문서/hwpx/hwp 만들기, 공문 작성, 개조식 보고서, 받은 한글 양식 채우기, 문구 수정, 텍스트 추출, 가독성·쪽 맞춤, 한글 없는 미리보기.
---

# hwpx-docs (Cloud VM & Portable Agent Skill)

Create, read, edit, fill, check, and preview `.hwpx` and `.hwp` documents using Python 3.10+ standard library only — no Hancom Office Hangul installation and no pip packages required.

## Resolve `hd` CLI

Resolve `hd` in this priority order and run it with `python3`:

1. Same skill folder (self-contained ZIP/folder bundle, e.g. Claude Duet / Pickle):
   `python3 "<skill_dir>/lib/hd.py"`
2. Environment variable (if set):
   `python3 "${HWPX_DOCS_ROOT}/lib/hd.py"`
3. Default clone location (Meta Muse Linux VM):
   `python3 ~/workspace/tools/hwpx-docs/lib/hd.py`

If the repository is not present yet and outbound git access is available:

```bash
git clone https://github.com/BlackBuddle/hwpx-docs.git ~/workspace/tools/hwpx-docs
```

## Core Workflow (Code Mode + Linux VM Safe)

1. **Look up only needed rules/keys** (saves tokens vs reading full docs):
   ```bash
   hd lookup spec "border"
   hd lookup rule "H27"
   hd lookup gongmun "붙임"
   hd lookup cmd pipe
   ```
2. **Create a document** (`.hwpx` or `.hwp` by output extension):
   ```bash
   # Single-turn build + pagefit + SVG/HTML preview (recommended)
   hd pipe make report.md out.hwpx --preview pages/ --no-png
   hd pipe make spec.json out.hwpx --preview pages/ --no-png

   # Direct builders (use .hwp extension to write HWP 5.0 without Hangul)
   hd md report.md out.hwpx
   hd build spec.json out.hwpx
   hd html page.html out.hwpx
   ```
3. **Official Korean documents (`공문`)**:
   - Start from `<root>/templates/gongmun.json` (or `report-gongmun` preset for 개조식 보고서).
   - Apply readability fixes and check official wording/format before delivery:
     ```bash
     hd readability spec.json --fix spec.json
     hd gongmun-check spec.json
     hd build spec.json out.hwpx
     ```
4. **Edit or fill a received `.hwpx` / `.hwp`**:
   ```bash
   hd slots form.hwpx
   hd pipe fill form.hwpx filled.hwpx --values values.json --preview pages/ --no-png
   # Or step-by-step:
   hd edit form.hwpx filled.hwpx --values values.json
   hd guard form.hwpx filled.hwpx --forbid 옛기관명
   hd text some.hwpx --md
   hd read some.hwpx spec.json
   ```
5. **Convert `.hwp` <-> `.hwpx` without Hangul**:
   ```bash
   hd hwp tohwpx in.hwp out.hwpx
   hd hwp fromhwpx in.hwpx out.hwp
   ```
6. **Preview without Hangul**:
   ```bash
   hd preview out.hwpx pages/ --no-png
   ```

## Linux / Cloud VM Rules & Verified Pitfalls

1. **Always pass `--no-png` on Linux VM**: Native PNG export in `preview`/`pipe` requires Windows Microsoft Edge. With `--no-png`, `hwpx-docs` writes `<stem>_p<N>.svg` and `<stem>_preview.html` cleanly on any OS.
2. **Chromium PNG screenshot sizing (if visual PNG is required)**: Do NOT capture at a wider viewport (e.g. `900px`), which adds false right-side whitespace next to an A4 sheet (`794px` at 96 dpi). Capture the `<svg>` page element directly at `794px` width.
3. **`convert` vs `.hwp` creation**: `hd convert` and `--backend hangul` require Windows + Hangul 2024 + pywin32 and do not run on Linux VM. However, generating `.hwp` files without Hangul works via `hd build`/`md`/`html` (with `.hwp` output extension) and `hd hwp fromhwpx`/`tohwpx`.
4. **Font fallback in VM previews**: Linux VMs typically lack Hangul fonts (`휴먼명조`, `함초롬바탕`). Local SVG/HTML previews render with fallback fonts, while the generated `.hwpx`/`.hwp` preserves exact template font names and opens with the original fonts in Hangul.
5. **Apply readability checks before delivery**: Fix orphan last lines, wide justified spacing, and narrow table cell wrapping via `hd readability spec.json --fix spec.json` (or `hd pipe make`) and verify official documents with `hd gongmun-check`.
6. **Expected `hd selftest` behavior on Linux VM**: 5 Windows/font-dependent modules (`render`, `check`, `tmpdir`, `pagefit`, `preview`) fail on Linux VM while core modules pass.
7. **Do not modify existing plugin paths**: Keep `skills/`, `plugin.json`, `.claude-plugin/`, `.codex-plugin/`, and `addons/` untouched.
