# hwpx-docs v0.5.0 Site Design Spec (Option B)

## D-01 Token Header
```yaml
bg:       { 0: "#0b0f14", 1: "#121821", 2: "#19212d" }   # slate dark canvas -> elevated panels
fg:       { 1: "#eef2f6", 2: "#9aa7b8" }                   # >= 4.5:1 AA contrast on bg-0/1/2
border:   { hairline: "#273140" }
accent:   { primary: "#d9503a", soft: "rgba(217, 80, 58, 0.14)" }
status:   { ok: "#3fb950", warn: "#d29922" }
sheet:    { paper: "#ffffff", frame: "#273140" }           # crisp A4 document contrast
font-sans: '"Pretendard Variable", Pretendard, system-ui, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif'
font-mono: 'ui-monospace, Consolas, monospace'
spacing:  "4 / 8 / 16 / 24 px scale"
radius:   "6 px (controls, code, badges) / 10 px (panels, modal)"
z-layers: "base: 1, deck: 10..30, sticky/modal: 100"
motion:   "<= 220ms cubic-bezier(0.2, 0.8, 0.2, 1); disabled under reduced-motion & ?flat=1"
breakpoints: "1440px (desktop), 1280px (compact desktop), 390px (mobile, <= 760px single-col)"
```

## Architecture & Visual Direction
- **Visual Tone**: Engineering / tool-grade dark high-contrast (`#0b0f14` canvas, `#121821` / `#19212d` hairline cards) paired with pure `#ffffff` A4 Hangul-rendered sheets so document typography and layout fidelity read clearly.
- **Anti-Slop Guardrails**: Zero purple/magenta gradients, zero neon glows, zero gradient headings, zero emoji icons in UI labels/tabs/buttons, zero decorative blobs or pulsing dots, zero external CDN dependencies.
- **Korean & Telemetry Typography**: `word-break: keep-all`, `overflow-wrap: break-word`, `font-variant-numeric: tabular-nums` on all telemetry metrics, version tags, and step counters. Every `<img>` sets exact intrinsic `width="794" height="1123"` and CSS `height: auto`.
- **4 Precision Motion Features** (gated behind `html.js-motion`, skipped under `@media (prefers-reduced-motion: reduce)` and `?flat=1`):
  1. **Hero 3-Sheet A4 Deck**: Interactive click/button/keyboard cycling across `gongmun-notice`, `report-markdown`, and `plan-workflow` with smooth `200ms` transform/opacity/z-index layering.
  2. **One-Shot Scroll Reveal**: Single `IntersectionObserver` (`<= 220ms`, stagger capped `<= 60ms`), never hiding content if observer is inactive or `?flat=1`.
  3. **Telemetry Bars & Count-Up**: Horizontal `scaleX(...)` bars (`--ok` / `--accent`) + `tabular-nums` count-up settled once on viewport entry (immediately 100% under `?flat=1` / reduced motion).
  4. **Accessible Platform Tabs & 7-Example Lightbox**: WAI-ARIA `tablist`/`tab`/`tabpanel` with sliding bottom indicator + copy-feedback live region, plus modal `role="dialog"` (`aria-modal="true"`, `Escape`, backdrop click, focus restoration).
