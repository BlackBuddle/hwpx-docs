---
name: hwpx-core
description: Make, read and check HWPX (OWPML, KS X 6101) and HWP (HWP 5.0) documents that 한컴오피스 한글 opens — JSON spec to HWPX or HWP builder, HWPX/HWP to spec reader, build-check loop, page renders. Use for 한글 문서/hwpx/hwp 만들기, hwp 파일, 한글 양식, reading or editing an HWPX or .hwp as data. Other hwpx-* skills add text, tables, objects, page, forms from images, 공문.
---

# HWPX and HWP core

`hd` below = `python "${CLAUDE_PLUGIN_ROOT}/lib/hd.py"` (Python 3.10+, standard library only; if `${CLAUDE_PLUGIN_ROOT}` is unset in Codex/Antigravity, resolve `<plugin_root>` as two levels up from this `SKILL.md`: `../../lib/hd.py`).

Every document is made from the same primitives (page, paragraphs, runs, tables, shapes, pictures), written by one
builder from a JSON spec. There are no per-form templates in code. The XML forms come from files saved by Hangul
2024 and are checked by round trips. Spec format: `${CLAUDE_PLUGIN_ROOT}/docs/spec.md`.

## HWPX and HWP

Both formats take the same commands. Name the output `.hwp` instead of `.hwpx` (`hd build spec.json out.hwp`, `hd md`, `hd html`) and the
document is written as HWP 5.0 with no Hangul; a received `.hwp` goes to `slots`, `edit`, `guard`, `text`, `read`, `preview`, `pagefit`,
`readability` the same way as a `.hwpx`. The table of every command and how it reaches a `.hwp` is `${CLAUDE_PLUGIN_ROOT}/docs/hwp-parity.md`.
A `.hwp` write that meets an object or value it does not know (none of the tested files shows it) stops with `UNSUPPORTED <element>` and writes nothing: then make the HWPX and
`hd convert` it with Hangul. Never name a ZIP `.hwp`.

## Which skill

| input or task | skill |
|---|---|
| fonts, paragraph spacing, links, notes, Markdown or HTML input, readability | hwpx-text |
| tables (merges, lines, fills, sizes) | hwpx-table |
| boxes, lines, text boxes, pictures, charts | hwpx-objects |
| page size, margins, columns, header/footer, page numbers | hwpx-page |
| an image of a form, "make it the same as this" | hwpx-from-image |
| fill or change a received HWPX (keep its look), HWPX to text or Markdown | hwpx-edit |
| 공문 (기안문, 시행문), 개조식 보고서 | hwpx-gongmun (text rules: gongmun-style) |
| Hangul's file-access prompt, passwords | hwpx-security |
| "읽기 좋게", 쪽 넘김 줄이기, 표 안 끊기게, 쪽 꽉 차게 (only when asked) | hwpx-readability |

## Build and check (every time)

1. Write `spec.json` (`docs/spec.md`). Use measured values (mm, pt), not guesses. Repeated looks: `styles` + `class`.
2. `hd build spec.json out.hwpx` — it also prints the readability findings (`RDnn ...`, `READABILITY ...`).
3. A new document: apply the safe fixes (`hd readability spec.json --fix spec.json`, then build again) and tell
   the user the advice items (RD15 auto-applies multi-level `hang`/`hang_under` to lists/bullets, RD16 clamps oversized tables & aligns flow margins, RD10 enables repeat_header on 3+ row marked tables, RD17 trims bottom-border overhang and moves `after` space to the next block's `before`/top margin; opt out of `hang` with `"hang": false`). `hd pipe make` also enables `widow`, normalizes `padding`/`"4pt"` gaps, adds bottom-center page numbers on 2+ page docs without a footer (`--no-page-num` to skip), auto-applies `--pagefit gongmun` on gongmun Markdown presets (`--pagefit none` to skip), and prints `PAGEFIT WARN` whenever an intermediate page fills < 85%. A reproduction: report the findings, change nothing (skill hwpx-text).
4. Windows + Hangul only, and only when you ask for it: `hd render hwpx out.hwpx pages/ --backend hangul` (Hangul opens a safe copy: no macros, no links to outside) -> `OPEN OK <file> pages <n>` and `pages/out_p<N>.png`.
   Before it, tell the user in one line: how many files, and that Hangul may ask once for file access ("모두 허용").
5. Compare with the target (`hd render side`, `hd img overlay`), fix, repeat. Give the user the HWPX and a PNG.
- **Fast path**: `hd pipe make|fill|run` chains build/edit -> check/guard -> preview in a single turn (`hd lookup cmd pipe`). Use `hd lookup spec|rule|gongmun|cmd <query>` to read targeted entries instead of full docs, and `hd preview ... --no-png` for fast intermediate SVG/HTML checks.

Read an existing file: `hd read in.hwpx spec.json` (unknown elements come out as raw `{"xml": ...}` and are written
back as given). Change the JSON, then `hd build`. To change only the text of a received file, use skill hwpx-edit
instead: it keeps every other byte.

## Facts that matter most (`${CLAUDE_PLUGIN_ROOT}/docs/rules.md`)

- Table `cols`/`heights` are outer cell sizes. A block table starts 1 mm right of the text area (outer margin):
  `"margin": 0` aligns it with the text.
- Body text starts at top margin + header length. Default page: A4, margins 20/20/20/15, header/footer 15 mm.
- Paragraph spacing is in pt; line spacing 160 % = 1.6 x font size per line.
- ○ □ ☐ ※ · are SYMBOL characters: `font` sets all 7 language fonts, so they follow it.
- Never answer Hangul's file-access prompt by code and never change Hangul security settings (skill hwpx-security).

## Files

- `docs/spec.md` (spec), `docs/rules.md` (XML rules + evidence), `docs/coverage.md` (every Hangul feature C1-C14;
  its builder column names the spec key of each feature), `docs/interfaces.md` (functions of each module). The keys of the
  feature packages (`master_pages`, `text_direction`, `dropcap`, `named_styles`, `toc`, `form`, `object` ...) are in
  `docs/spec.md` section "More keys of the feature packages"; each skill lists the keys of its area.
- `lib/hwpx_docs/` modules core, text, table, objects, page, edit, extract, render, check (a feature package registers
  its own commands and self-test: `docs/interfaces.md`); `hd selftest` runs every self-test and
  the 271 fixture round trips (`tests/fixtures`).
