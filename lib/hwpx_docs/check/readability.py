"""Readability check of a document (user 2026-11-14: "한글문서 만들때 가독성도 신경써야할거 같은데").

  python readability.py <file.hwpx | spec.json> [--fix out.json]
  python readability.py --selftest

Each finding is one line "RDnn <where>: <problem> -> <fix>". Line layout comes from textfit.py (real font widths).
A reproduction (image, HTML, an existing form) must look like its target: report the findings to the user and change
nothing. A new document (Markdown, a description) gets the safe fixes (marked "fix"): md2hwpx.py applies them unless
--keep; --fix here writes a fixed spec. Other findings are advice: they change the design, so the user decides.

| id | problem | threshold | fix |
|---|---|---|---|
| RD01 | a line break inside a Korean word | word_break char and a break between two Hangul syllables | word_break word |
| RD02 | wide gaps in a justified line | each gap > 1.8 x a normal space | advice: left align, condense, or reword |
| RD03 | dense lines | 2+ lines and line spacing < 140 % (table cell < 120 %) | 160 % (cell 130 %) |
| RD04 | small text | < 9 pt | advice |
| RD05 | long lines | > 50 Korean characters per line | advice: wider margins, 2 columns |
| RD06 | low contrast on its fill | contrast ratio < 4.5 | black or white text |
| RD07 | text near the cell lines | cell margin left/right < 1.0 mm or top/bottom < 0.3 mm | Hangul default 1.8 / 0.5 mm |
| RD08 | heading far from its text | space above <= space below | advice; keep_next on (fix) |
| RD09 | many font families | > 3 | advice |
| RD10 | table header not marked, long table | 3+ rows, row 1 not bold and no fill; 15+ rows and no repeat | advice; repeat_header (fix) |
| RD11 | empty paragraphs for space | 2+ empty paragraphs in a row | advice: use before/after |
| RD12 | long centred text | 3+ lines centred | advice: left or justify |
| RD13 | space next to a block table that Hangul drops | `before` on the paragraph after a table or on the table block (rules W05) | move it to the table margin |
| RD14 | short last line | 2+ lines (justify or left), last line narrower than 30 % of the line, or 2 words or fewer that fill less than 60 % | `spacing` (자간) of the whole paragraph: tighten 1 % steps to -8 % until the last line is gone; else loosen to +4 % until the last line passes |
| RD15 | list or bullet item without hanging vertical alignment | non-heading bullet/numbered item with `hang` unset and `indent >= 0` (2+ lines or adjacent list sibling) | set `hang: <level>` (+ `hang_under: true` on sub-levels; opt-out with `hang: false`) |
| RD16 | table wider than container or flow table offset by default 1 mm left margin | `cols` sum > container width, or flow table without `margin` matching full width | proportionally scale `cols` to fit; set `margin: [0, 0, 1, 1]` |
| RD17 | bottom border overhang or tight gap into the next block | `border.bottom` (or full `border`) with `border_offset` bottom > 0, `after > 0`, or < 4.5 pt separation to the next block | set `border_offset` bottom and `after` to 0; move `max(after, 5.5)` pt to next paragraph `before` or table top margin |
"""
from ..core import tmpdir
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
from ..core import read as hwpx2spec
from ..core import textfit
from ..core.layout import Layout, Para, mm, text_of

HANGUL = re.compile('[가-힣]')
TABLE_INTRO = re.compile(r'((아래|다음|위)\s*의?\s*(표|그림|도표|사진)|다음과\s*같|아래와\s*같|[:：]\s*$)')
SYM_RANKS = (
    (re.compile(r'^[□■▪][ \t]+\S'), 0),
    (re.compile(r'^[○◦●][ \t]+\S'), 1),
    (re.compile(r'^[-–—][ \t]+\S'), 2),
    (re.compile(r'^[·•※▶▷▸★☆✓✔☑☐][ \t]+\S'), 3),
)
ORD_RANKS = (
    (re.compile(r'^\d{1,2}\.[ \t]+\S'), 0),
    (re.compile(r'^[가-하]\.[ \t]+\S'), 1),
    (re.compile(r'^\d{1,2}\)[ \t]+\S'), 2),
    (re.compile(r'^[가-하]\)[ \t]+\S'), 3),
    (re.compile(r'^\(\d{1,2}\)[ \t]+\S'), 4),
    (re.compile(r'^\([가-하]\)[ \t]+\S'), 5),
    (re.compile(r'^[①-⑳][ \t]+\S'), 6),
)
TIGHT, LOOSE = 8, 4                 # RD14: the most that the 자간 changes, in % of the font size (D4)
MIN_WORDS, MIN_FILL = 3, 0.30       # RD14: a last line needs 3 words, and 30 % of the line
SAFE = 2.0                          # RD14: pt that the fixed paragraph keeps free on its lines (textfit vs Hangul)
WORDS_FILL = 0.60                  # ... but 1-2 long words that fill 60 % of the line or more are not a gap (my reading of D4)


def _first_run_text(b):
    p = b.get('p', '') if isinstance(b, dict) else b
    if isinstance(p, str):
        return p
    if isinstance(p, list) and p:
        return p[0] if isinstance(p[0], str) else str(p[0].get('t', '')) if isinstance(p[0], dict) else ''
    return ''


def _list_marker_level(text):
    for rx, rank in SYM_RANKS:
        if rx.match(text):
            return ('sym', rank)
    for rx, rank in ORD_RANKS:
        if rx.match(text):
            return ('ord', rank)
    return None


def _list_marker(text):
    m = _list_marker_level(text)
    return m[0] if m else None


def luminance(c):
    c = (c or '#000000').lstrip('#')
    rgb = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)] if len(c) == 6 else [0, 0, 0]
    rgb = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def visible(line):
    return bool(line) and not str(line).startswith('none')


def _has_bottom_border(pr):
    bd = pr.get('border')
    if isinstance(bd, dict):
        return visible(bd.get('bottom'))
    if isinstance(bd, str):
        return visible(bd)
    return False


def marked(cell):
    """A cell that looks like a header or label: fill, or bold text."""
    return isinstance(cell, dict) and bool(cell.get('fill') or cell.get('bold') or any(
        isinstance(x, dict) and (x.get('bold') or any(isinstance(r, dict) and r.get('bold') for r in
                                                      (x['p'] if isinstance(x.get('p'), list) else [])))
        for x in cell.get('blocks', [])))


def last_line(p):
    """(words, fill) of the last line of Para `p`: number of space separated words, width / width of a later line."""
    s, e = p.lines[-1]
    seg = p.cs[s:e]
    while seg and seg[-1][0] == ' ':
        seg = seg[:-1]
    words = ''.join(c for c, _ in seg).split()
    other = textfit.widths(p.props, p.width)[1]
    return len(words), (sum(w for _, w in seg) / other if other > 0 else 1.0), ''.join(words[-1:])


def describe_last(p):
    words, fill, tail = last_line(p)
    return f'last line "{tail}" {words} word{"s" if words != 1 else ""} ({fill * 100:.0f} %)'


def short_last(p):
    w, fill, _ = last_line(p)
    return fill < MIN_FILL or (w < MIN_WORDS and fill < WORDS_FILL)


def spacing_fix(p):
    """RD14 (D4): the smallest 자간 change that removes a short last line -> new spacing (%) or None.
    First tighten (1 % steps, at most TIGHT): the paragraph has one line less. Else loosen (at most LOOSE): the same
    line count and a last line that passes. Layout by textfit.wrap with the new spacing."""
    base = p.props.get('spacing') or 0
    n = len(p.lines)
    for d in [-i for i in range(1, TIGHT + 1)] + list(range(1, LOOSE + 1)):
        # the test line is SAFE pt narrower: Hangul wrapped a cell line that textfit fitted with 0.8 pt to spare (measured,
        # rules.md H-row); 2.2 pt to spare was right
        q = Para(p.block, dict(p.props, spacing=base + d, right=(p.props.get('right') or 0) + SAFE), p.width, p.fill,
                 p.where, p.cell)
        if (len(q.lines) < n) if d < 0 else (len(q.lines) == n and not short_last(q)):
            return base + d
    return None


class Check(Layout):
    """The rules RD01-RD15 on the layout of a spec (core/layout.py)."""

    def __init__(self, spec):
        super().__init__(spec)
        self.findings = []

    def add(self, rid, where, msg, fix=None):
        self.findings.append((rid, where, msg, fix))

    def run(self):
        sizes = {}
        for p in self.paras:
            sizes[p.props['size']] = sizes.get(p.props['size'], 0) + len(p.text)
        body = max(sizes, key=sizes.get) if sizes else 10
        fonts = set()
        empty = 0
        rd15_cands = []

        def _sib_marker(blk):
            if isinstance(blk, dict):
                if 'p' not in blk:
                    return None
                eb = self.eff(blk)
                if eb.get('bold') and len(text_of(eb.get('p', ''))) < 40:
                    return None
            return _list_marker(_first_run_text(blk))

        for i, p in enumerate(self.paras):
            pr, text = p.props, p.text
            short = text.strip()[:24]
            fonts.add(pr.get('font'))
            if not text.strip():
                # a small empty paragraph (< 8 pt) is an exact spacer; full-size blank lines give uneven space
                empty = empty + 1 if not p.cell and pr['size'] >= 8 else 0
                if empty == 2:
                    self.add('RD11', p.where, '2+ empty paragraphs used as space', None)
                continue
            empty = 0
            nl = len(p.lines)
            # RD01 break inside a Korean word
            if pr.get('word_break', 'char') == 'char' and any(
                    e < len(p.cs) and HANGUL.match(p.cs[e - 1][0]) and HANGUL.match(p.cs[e][0]) for _, e in p.lines[:-1]):
                self.add('RD01', p.where, f'line break inside a word "{short}"',
                         lambda b=p.block: b.update(word_break='word'))
            # RD02 gaps in justified lines
            if pr.get('align') == 'justify' and nl > 1:
                first, other = textfit.widths(pr, p.width)
                for k, (s, e) in enumerate(p.lines[:-1]):
                    seg = p.cs[s:e]
                    while seg and seg[-1][0] == ' ':
                        seg = seg[:-1]
                    gaps = [w for ch, w in seg if ch == ' ']
                    if gaps:
                        extra = ((first if k == 0 else other) - sum(w for _, w in seg)) / len(gaps)
                        if extra > 0.8 * sum(gaps) / len(gaps):     # each gap at least 1.8 x a normal space
                            fx2 = None
                            if isinstance(p.block, dict):
                                if p.cell and 'align' not in p.block:
                                    def fx2(b=p.block):
                                        b['align'] = 'left'
                                    fx2.hint = 'align: left'
                                elif not p.cell and (pr.get('condense') or 0) == 0 and 'condense' not in p.block:
                                    def fx2(b=p.block):
                                        b['condense'] = 15
                                    fx2.hint = 'condense: 15'
                            self.add('RD02', p.where, f'justified line {k + 1}: each gap {extra / pr["size"]:.1f} em '
                                                      f'wider than a space "{short}"', fx2)
                            break
            # RD03 dense lines
            line = pr.get('line', 160)
            low = 120 if p.cell else 140
            if nl > 1 and isinstance(line, (int, float)) and line < low:
                self.add('RD03', p.where, f'{nl} lines at {line} % spacing "{short}"',
                         lambda b=p.block, v=130 if p.cell else 160: b.update(line=v))
            # RD04 small text, RD05 long lines
            if pr['size'] < 9:
                self.add('RD04', p.where, f'{pr["size"]} pt text "{short}"', None)
            if not p.cell and nl > 1 and pr['size'] == body and textfit.widths(pr, p.width)[1] / pr['size'] > 50:
                self.add('RD05', p.where, f'about {textfit.widths(pr, p.width)[1] / pr["size"]:.0f} characters per line',
                         None)
            # RD06 contrast
            bg = p.fill or '#FFFFFF'
            fg = pr.get('color', '#000000')
            if contrast(fg, bg) < 4.5:
                to = '#000000' if contrast('#000000', bg) >= contrast('#FFFFFF', bg) else '#FFFFFF'
                self.add('RD06', p.where, f'text {fg} on {bg}: contrast {contrast(fg, bg):.1f}',
                         lambda b=p.block, v=to: b.update(color=v))
            # RD08 heading spacing and keep_next (neighbours in the same list; a table gives its outer margin)
            nxt = self.paras[i + 1] if i + 1 < len(self.paras) else None
            heading_like = not p.cell and nl == 1 and len(text) < 40 and (pr.get('bold') or pr['size'] >= body + 2)
            if (heading_like
                    and nxt is not None and nxt.block is p.next and nxt.text.strip()
                    and nxt.props['size'] < pr['size'] + 0.1
                    and not (nxt.props.get('bold') and nxt.props['size'] == pr['size'])):
                def space(b, side):         # side 'after' of the block above, 'before' of the block below
                    if not isinstance(b, dict):
                        return 0
                    b = self.eff(b)
                    if 'table' in b:
                        m = b['table'].get('margin', 1)
                        m = m if isinstance(m, list) else [m] * 4
                        return mm(m[3 if side == 'after' else 2]) / textfit.PT_MM
                    return b.get(side, 0) or 0
                above = round(space(p.prev, 'after') + pr.get('before', 0), 1)
                below = round(pr.get('after', 0) + space(p.next, 'before'), 1)
                if p.prev is not None and above <= below and above + below > 0:      # not the first block
                    self.add('RD08', p.where, f'heading "{short}": {above} pt above <= {below} pt below', None)
                if not pr.get('keep_next'):
                    self.add('RD08', p.where, f'heading "{short}" can end a page alone',
                             lambda b=p.block: b.update(keep_next=True))
            elif (not p.cell and not heading_like
                    and ((nl <= 2 and len(text.strip()) <= 120)
                         or (nl <= 3 and len(text.strip()) <= 180 and bool(TABLE_INTRO.search(text))))
                    and not pr.get('keep_next') and isinstance(p.block, dict) and 'keep_next' not in p.block
                    and isinstance(p.next, dict) and any(k in p.next for k in ('table', 'pic', 'chart'))):
                def fx_intro(b=p.block):
                    b['keep_next'] = True
                fx_intro.hint = 'keep_next: true'
                self.add('RD08', p.where, f'intro paragraph "{short}" can separate from the following table/figure', fx_intro)
            # RD14 short last line (a table cell too: Hangul fits its row to the lines)
            if nl >= 2 and pr.get('align', 'justify') in ('justify', 'left') and short_last(p):
                what = describe_last(p)
                new = spacing_fix(p)
                if new is None:
                    self.add('RD14', p.where, f'{what}; no 자간 change within -{TIGHT} to +{LOOSE} % helps (advice: reword)', None)
                else:
                    def fx(b=p.block, v=new):
                        b.update(spacing=v)
                    fx.hint = f'spacing {new - (pr.get("spacing") or 0):+d} %'
                    self.add('RD14', p.where, what, fx)
            # RD12 long centred text
            if pr.get('align') == 'center' and nl >= 3:
                self.add('RD12', p.where, f'{nl} centred lines "{short}"', None)
            # RD17 bottom border overhang or tight gap extending below paragraph into next block
            if isinstance(p.block, dict) and _has_bottom_border(pr):
                nxt_eff = self.eff(p.next) if isinstance(p.next, dict) else {}
                if not (pr.get('border_connect') and nxt_eff.get('border_connect')):
                    boff = pr.get('border_offset', 0)
                    if isinstance(boff, (int, float)):
                        boff = [float(boff)] * 4 if boff > 0 else [0, 0, 0, 0]
                    elif isinstance(boff, list) and len(boff) == 4:
                        boff = list(boff)
                    else:
                        boff = [0, 0, 0, 0]
                    cur_after = float(pr.get('after', 0) or 0)
                    if isinstance(p.next, dict) and 'p' in p.next:
                        nxt_empty = not text_of(p.next.get('p', '')).strip()
                        nxt_kind = 'empty' if nxt_empty else 'para'
                        nxt_gap_pt = 99.0 if nxt_empty else float(nxt_eff.get('before', 0) or 0)
                    elif isinstance(p.next, dict) and 'table' in p.next:
                        nxt_kind = 'table'
                        t_nxt = p.next['table']
                        tm = t_nxt.get('margin', 1)
                        tm_list = [float(x) if isinstance(x, (int, float)) else mm(x)
                                   for x in (tm if isinstance(tm, list) and len(tm) == 4 else [tm] * 4)]
                        nxt_gap_pt = tm_list[2] / textfit.PT_MM + (float(nxt_eff.get('before', 0) or 0) if t_nxt.get('inline') else 0.0)
                    elif isinstance(p.next, dict) and isinstance(p.next.get('gap'), (int, float)):
                        nxt_kind = 'gap'
                        nxt_gap_pt = float(p.next['gap'])
                    else:
                        nxt_kind = None
                        nxt_gap_pt = 99.0
                    need_sep = (p.next is not None) and (cur_after > 0 or nxt_gap_pt < 4.5)
                    if boff[3] > 0 or need_sep:
                        need_pt = round(max(cur_after, 5.5), 1)
                        cur_nxt_before = float(nxt_eff.get('before', 0) or 0) if nxt_kind == 'para' else 0.0
                        def fx_bsep(b=p.block, boff_val=[boff[0], boff[1], boff[2], 0], fix_boff=(boff[3] > 0),
                                    fix_sep=need_sep, nk=nxt_kind, nb=p.next, npt=need_pt, cnb=cur_nxt_before):
                            if fix_boff:
                                b['border_offset'] = boff_val
                            if fix_sep:
                                b['after'] = 0
                                if nk == 'para':
                                    nb['before'] = round(max(cnb, npt), 1)
                                elif nk == 'table':
                                    tn = nb['table']
                                    cur = tn.get('margin', 1)
                                    m = [float(x) if isinstance(x, (int, float)) else mm(x)
                                         for x in (cur if isinstance(cur, list) and len(cur) == 4 else [cur] * 4)]
                                    m[2] = round(max(m[2], npt * textfit.PT_MM), 2)
                                    tn['margin'] = m
                                elif nk == 'gap':
                                    nb['gap'] = round(max(float(nb['gap']), npt), 1)
                        hints = []
                        if boff[3] > 0:
                            hints.append('border_offset bottom -> 0')
                        if need_sep:
                            hints.append(f'after -> 0, next gap >= {need_pt} pt')
                        fx_bsep.hint = '; '.join(hints)
                        self.add('RD17', p.where, 'bottom border collides with the next block', fx_bsep)
            # RD15 list or bullet item without hanging vertical alignment (opt-out: "hang": false)
            if (isinstance(p.block, dict) and 'p' in p.block
                    and pr.get('hang') is None and (pr.get('indent') or 0) >= 0
                    and pr.get('align', 'justify') not in ('center', 'right')
                    and not heading_like
                    and not (p.cell and any(k in p.block for k in ('cs', 'rs', 'valign', 'diag', 'diag_line', 'pad', 'formula')))):
                mkey = _list_marker_level(_first_run_text(p.block))
                if mkey:
                    sibs = [_sib_marker(x) for x in (p.prev, p.next) if x is not None]
                    has_sib = (any(sibs) if mkey[0] == 'sym' else (mkey[0] in sibs))
                    if nl >= 2 or has_sib:
                        rd15_cands.append((p, mkey, short))
        # Resolve multi-level hierarchy for contiguous RD15 runs
        stack = []
        prev_p = None
        for p, mkey, short in rd15_cands:
            if prev_p is None or p.prev is not prev_p.block:
                stack = []
            if mkey in stack:
                del stack[stack.index(mkey) + 1:]
            else:
                for idx, sk in enumerate(stack):
                    if sk[0] == mkey[0] and sk[1] >= mkey[1]:
                        del stack[idx:]
                        break
                stack.append(mkey)
            lv = stack.index(mkey)
            has_left = (p.block.get('left') or 0) > 0 or (self.eff(p.block).get('left') or 0) > 0
            if lv == 0 or has_left:
                def fx_hang(b=p.block, lvl=lv):
                    b['hang'] = lvl
                fx_hang.hint = f'hang: {lv}'
            else:
                def fx_hang(b=p.block, lvl=lv):
                    b['hang'] = lvl
                    b['hang_under'] = True
                fx_hang.hint = f'hang: {lv}, hang_under: true'
            self.add('RD15', p.where, f'list item without vertical alignment "{short}"', fx_hang)
            prev_p = p
        if len(fonts - {None}) > 3:
            self.add('RD09', 'document', f'{len(fonts)} font families: {", ".join(sorted(f for f in fonts if f))}', None)
        for cell, pad, where, has_text, tline in self.cells:
            b = cell.get('border', tline)
            side = {k: (b.get(k, tline) if isinstance(b, dict) else b) for k in ('left', 'right', 'top', 'bottom')}
            near = [(side['left'], pad[0], 1.0), (side['right'], pad[1], 1.0), (side['top'], pad[2], 0.3),
                    (side['bottom'], pad[3], 0.3)]
            if has_text and any(visible(line) and v < limit for line, v, limit in near):  # only sides with a line
                self.add('RD07', where, 'cell margins ' + '/'.join(f'{x:.1f}' for x in pad) + ' mm',
                         lambda c=cell: c.update(pad=[1.8, 1.8, 0.5, 0.5]))
        for where, t, b, side, pt in self.lost:          # rules W05: Hangul drops this space
            def move(t=t, b=b, side=side, pt=pt):
                m = t.get('margin', 1)
                m = list(m) if isinstance(m, list) else [m] * 4
                k = 3 if side == 'bottom' else 2
                m[k] = round(max(m[k], pt * textfit.PT_MM), 2)
                t['margin'] = m
                b['before'] = 0
            self.add('RD13', where, f'{pt} pt before {"the paragraph after a table" if side == "bottom" else "a table"}'
                                    f' is not shown by Hangul; use the table {side} margin', move)
        for t, where in self.tables:
            avail_w = self.table_widths.get(id(t), 170.0)
            cols = t.get('cols') or []
            total = sum(mm(c) for c in cols)
            if cols and total > avail_w + 0.5:
                scale = avail_w / total
                scaled = [round(mm(c) * scale, 2) for c in cols]
                diff = round(avail_w - sum(scaled), 2)
                if diff and scaled:
                    widest = max(range(len(scaled)), key=lambda idx: scaled[idx])
                    scaled[widest] = round(scaled[widest] + diff, 2)
                def fx_cols(tbl=t, nc=scaled):
                    tbl['cols'] = nc
                fx_cols.hint = f'scale cols to {avail_w:.1f} mm'
                self.add('RD16', where, f'table width {total:.1f} mm exceeds container {avail_w:.1f} mm', fx_cols)
            if not t.get('inline') and 'margin' not in t and total >= avail_w - 2.0:
                def fx_margin(tbl=t):
                    cur = tbl.get('margin', 1)
                    m = [float(x) if isinstance(x, (int, float)) else mm(x)
                         for x in (cur if isinstance(cur, list) and len(cur) == 4 else [cur] * 4)]
                    m[0], m[1] = 0, 0
                    tbl['margin'] = m
                fx_margin.hint = 'margin left/right -> 0'
                self.add('RD16', where, 'flow table uses 1 mm default left margin (offset from body text)', fx_margin)
            rows = t.get('rows', [])
            if len(rows) >= 3:
                cells = [[self.eff(c) for c in (r.get('cells', []) if isinstance(r, dict) else r)] for r in rows]
                head_row = any(marked(c) for c in cells[0]) or (isinstance(rows[0], dict) and
                                                                rows[0].get('style', {}).get('bold'))
                label_col = all(r and marked(r[0]) for r in cells)       # key-value table: labels in column 1
                if not head_row and not label_col:
                    self.add('RD10', where, 'row 1 of the table is not marked as a header (bold or fill)', None)
                elif head_row and not (label_col and not all(marked(c) for c in cells[0])) and not t.get('header_rows') and t.get('repeat_header') is not False:
                    def fx_head(tbl=t):
                        tbl['header_rows'] = 1
                        tbl['repeat_header'] = True
                    fx_head.hint = 'header_rows: 1, repeat_header: true'
                    self.add('RD10', where, f'{len(rows)} rows with marked header: enable repeat_header', fx_head)
            # Hangul repeats the rows marked as header rows; repeat_header is on unless set to false
            if len(rows) >= 15 and (not t.get('header_rows') or t.get('repeat_header') is False):
                self.add('RD10', where, f'{len(rows)} rows: header not repeated on the next page',
                         lambda t=t: t.update(repeat_header=True, header_rows=t.get('header_rows') or 1))
        return self.findings


def check(spec):
    """Findings [(id, where, message, fix or None)]; a fix changes `spec` in place when fix() runs."""
    return Check(spec).run()


def report_only(spec, out=print):
    """For a reproduction: list the findings, change nothing."""
    import copy
    report(check(copy.deepcopy(spec)), out)


def fix(findings):
    """Apply the safe fixes; returns the number applied."""
    n = 0
    for _, _, _, f in findings:
        if f:
            f()
            n += 1
    return n


def report(findings, out=print):
    for rid, where, msg, f in findings:
        out(f'{rid} {where}: {msg}' + (f' -> {getattr(f, "hint", "fix")}' if f else ''))
    ids = {}
    for rid, *_ in findings:
        ids[rid] = ids.get(rid, 0) + 1
    out('READABILITY ' + (' '.join(f'{k}x{v}' for k, v in sorted(ids.items())) or 'OK'))


def selftest():
    spec = {'body': [
        {'p': '제목', 'size': 14, 'bold': True, 'before': 0, 'after': 10},
        {'p': '가나다라마바사아자차카타파하' * 6, 'size': 10, 'line': 110, 'word_break': 'char'},
        {'p': '흐린 글자', 'color': '#BBBBBB'},
        '', '',
        {'table': {'cols': [40, 40], 'pad': [0.2, 0.2, 0.1, 0.1], 'rows': [['가', '나'], ['1', '2'], ['3', '4']], 'inline': False}},
        {'p': '표 다음 문단', 'class': 'spaced'}], 'styles': {'spaced': {'before': 10}}}
    f = check(spec)
    ids = sorted({x[0] for x in f})
    assert ids == ['RD01', 'RD03', 'RD06', 'RD07', 'RD08', 'RD10', 'RD11', 'RD13'], (ids, f)
    assert fix(f) >= 6
    b = spec['body']
    assert b[1]['word_break'] == 'word' and b[1]['line'] == 160 and b[2]['color'] == '#000000' and b[0]['keep_next']
    assert b[5]['table']['rows'][0][0]['pad'] == [1.8, 1.8, 0.5, 0.5]
    assert b[6]['before'] == 0 and b[5]['table']['margin'] == [1, 1, 1, 3.53], (b[6], b[5]['table'].get('margin'))
    # RD14: a last line of one word; the 자간 fix removes the line (tighten) or fills it (loosen)
    base = {'font': '함초롬바탕', 'size': 12, 'align': 'justify', 'word_break': 'word'}
    for extra in range(40):
        txt = '가나다라마 ' * 16 + '가' * extra + '나다 경우.'
        sp = {'page': {'size': [210, 297]}, 'defaults': base, 'body': [{'p': txt}]}
        rd = [x for x in check(sp) if x[0] == 'RD14']
        if rd and rd[0][3]:
            n0 = textfit.count_lines(dict(base, p=txt), 170)
            assert fix(rd) == 1 and sp['body'][0]['spacing'] != 0
            assert textfit.count_lines(dict(base, p=txt, spacing=sp['body'][0]['spacing']), 170) <= n0
            assert not [x for x in check(sp) if x[0] == 'RD14'], 'fixed: no RD14 left'
            break
    else:
        raise AssertionError('RD14 not found')
    assert report([rd[0]], lambda s: None) is None
    # a cell under a row-span cell sits in the next column: its width is that column's (Layout, as the builder places cells)
    rs = {'body': [{'table': {'cols': [30, 95], 'inline': False, 'rows': [[{'p': '가', 'rs': 2}, {'p': '나'}], [{'p': '다'}]]}}]}
    cell = [p for p in Layout(rs).paras if p.text == '다'][0]
    assert abs(cell.width - (95 - 3.6)) < 0.1, cell.width
    # RD15: automatic hanging vertical alignment for list/bullet items in body and table cell blocks
    from ..core import build as core_build
    rd15_spec = {
        'page': {'size': [210, 297]},
        'defaults': {'font': '함초롬바탕', 'size': 10, 'align': 'justify', 'word_break': 'word'},
        'body': [
            {'p': '1. 제목', 'size': 13, 'bold': True},
            {'p': '○ ' + '가나다라 ' * 25},
            {'p': '1. 첫째 항목'},
            {'p': '10. ' + '열번째 항목 내용입니다. ' * 8},
            {'p': '○ 예외 항목', 'hang': False},
            {'table': {'cols': [120], 'rows': [[{'blocks': [
                {'p': [{'t': '1. 요약: ', 'bold': True}, '내용 ' * 30]},
                {'p': '2. 다음 항목'}
            ]}]]}},
        ],
    }
    f15 = [x for x in check(rd15_spec) if x[0] == 'RD15']
    assert len(f15) == 5, (len(f15), f15)
    assert fix(f15) == 5
    core_build.resolve_hang(rd15_spec)
    assert rd15_spec['body'][0].get('hang') is None, 'heading must not get hang'
    assert rd15_spec['body'][4].get('hang') is False, 'opt-out hang: false preserved'
    assert rd15_spec['body'][1]['indent'] < 0 and '\t' in rd15_spec['body'][1]['p']
    assert rd15_spec['body'][2]['indent'] == rd15_spec['body'][3]['indent'] < 0
    cell_blocks = rd15_spec['body'][5]['table']['rows'][0][0]['blocks']
    assert cell_blocks[0]['indent'] < 0 and cell_blocks[0]['tabs'].get('auto_left')
    assert not [x for x in check(rd15_spec) if x[0] == 'RD15'], 'no RD15 left after fix + resolve_hang'
    # Multi-level RD15 + RD16 + 3-row RD10 + RD08 intro + RD02 condense/cell + RD17 border_offset
    multi_spec = {
        'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20, 'top': 20, 'bottom': 15}},
        'defaults': {'font': '함초롬바탕', 'size': 10, 'align': 'justify', 'word_break': 'word'},
        'body': [
            {'p': '제목 밑줄', 'size': 13, 'bold': True, 'border': {'bottom': '0.3mm solid #1B365D'}, 'border_offset': 1.2},
            {'p': '□ 1단계 상위 항목'},
            {'p': '○ 2단계 하위 항목'},
            {'p': '- 3단계 세부 항목 내용입니다. ' * 6},
            {'p': '아래 표는 주요 점검 항목을 요약한 것입니다.'},
            {'table': {'cols': [50, 135], 'inline': False, 'rows': [
                [{'p': '구분', 'fill': '#EEE', 'bold': True}, {'p': '내용', 'fill': '#EEE', 'bold': True}],
                ['가', '항목 A'],
                ['나', '항목 B'],
            ]}},
            {'p': '수퍼울트라긴영문단어테스트용가나다라 아주긴단어Supercalifragilisticexpialidocious테스트입니다. ' * 2},
            {'table': {'cols': [32], 'rows': [[{'p': '가나다라마바사 아자차카타파하 테스트'}]]}},
        ],
    }
    mf = check(multi_spec)
    mids = {x[0] for x in mf}
    assert {'RD15', 'RD16', 'RD10', 'RD08', 'RD17'} <= mids, (mids, mf)
    assert fix(mf) >= 7
    core_build.resolve_hang(multi_spec)
    mb = multi_spec['body']
    assert mb[0]['border_offset'] == [1.2, 1.2, 1.2, 0] and mb[0]['after'] == 0, mb[0]
    assert mb[1]['before'] == 5.5, mb[1]
    assert not [x for x in check(multi_spec) if x[0] == 'RD17'], 'RD17 must be idempotent'
    assert mb[1]['hang'] == 0 and mb[2]['hang'] == 1 and mb[2].get('hang_under') is True
    assert mb[3]['hang'] == 2 and mb[3].get('hang_under') is True
    assert mb[4].get('keep_next') is True
    assert round(sum(mb[5]['table']['cols']), 1) == 170.0, mb[5]['table']['cols']
    assert mb[5]['table']['margin'] == [0, 0, 1, 1], mb[5]['table']
    assert mb[5]['table']['header_rows'] == 1 and mb[5]['table']['repeat_header'] is True
    # Also verify RD17 idempotency with class-inherited after + coexistence of RD17/RD16/RD13 around a flow table
    rd17_spec = {
        'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20}},
        'defaults': {'font': '함초롬바탕', 'size': 10, 'align': 'justify', 'word_break': 'word'},
        'styles': {'h1': {'size': 12.5, 'bold': True, 'after': 4, 'border': {'bottom': '0.35mm solid #1B365D'}, 'border_offset': 1.2}},
        'body': [
            {'class': 'h1', 'p': '1. 첫째 제목'},
            {'p': '본문 문단입니다.'},
            {'class': 'h1', 'p': '2. 표 앞 제목'},
            {'table': {'cols': [85, 85], 'inline': False, 'rows': [['가', '나'], ['1', '2'], ['3', '4']]}},
            {'p': '표 다음 문단', 'before': 9},
        ],
    }
    f17 = check(rd17_spec)
    assert fix(f17) >= 4
    rb = rd17_spec['body']
    assert rb[0]['after'] == 0 and rb[0]['border_offset'] == [1.2, 1.2, 1.2, 0] and rb[1]['before'] == 5.5, rb[:2]
    assert rb[2]['after'] == 0 and rb[3]['table']['margin'][0] == 0 and rb[3]['table']['margin'][1] == 0, rb[2:4]
    assert rb[3]['table']['margin'][2] >= 1.94 and rb[3]['table']['margin'][3] == 3.17 and rb[4]['before'] == 0, rb[3:]
    assert not [x for x in check(rd17_spec) if x[0] == 'RD17'], 'RD17 must stay clean after fix'
    # Also verify RD02 auto-fix on body (condense) and narrow cell (align: left)
    rd2_spec = {
        'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20}},
        'defaults': {'font': '함초롬바탕', 'size': 10, 'align': 'justify', 'word_break': 'word'},
        'body': [
            {'p': '가 나 ' + '초장문단어테스트Supercalifragilisticexpialidocious가나다라마바사아자차 ' * 2},
            {'table': {'cols': [24], 'rows': [[{'p': '가 나 초장문단어테스트Supercalifragilistic'}]]}},
        ],
    }
    f2 = [x for x in check(rd2_spec) if x[0] == 'RD02']
    assert len(f2) == 2 and all(x[3] for x in f2), f2
    assert fix(f2) == 2
    assert rd2_spec['body'][0]['condense'] == 15
    assert rd2_spec['body'][1]['table']['rows'][0][0]['align'] == 'left'
    # Verify 3-line generic body paragraph before a table does not trigger RD08 keep_next, while explicit intro cue does
    intro_spec = {
        'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20}},
        'defaults': {'font': '함초롬바탕', 'size': 10.5, 'align': 'justify', 'word_break': 'word'},
        'body': [
            {'p': '가' * 40 + ' ' + '나' * 40 + ' ' + '다' * 45 + ' 일반 설명입니다.'},
            {'table': {'cols': [85, 85], 'rows': [['가', '나'], ['1', '2']]}},
            {'p': '아래 표는 주요 기준을 ' + '가' * 35 + ' ' + '나' * 35 + ' ' + '다' * 35 + ' 정리한 것입니다.'},
            {'table': {'cols': [85, 85], 'rows': [['가', '나'], ['1', '2']]}},
        ],
    }
    f_intro = [x for x in check(intro_spec) if x[0] == 'RD08']
    assert len(f_intro) == 1 and f_intro[0][1] == 'p3', f_intro
    fix(f_intro)
    assert 'keep_next' not in intro_spec['body'][0] and intro_spec['body'][2].get('keep_next') is True
    print('READABILITY SELFTEST PASS')


def main(args):
    if args and args[0] == '--selftest':
        return selftest()
    src = args[0]
    if src.lower().endswith('.hwpx'):
        spec = hwpx2spec.read(src, os.path.join(tmpdir.mkdtemp('rd_'), 'spec.json'))
    else:
        spec = json.load(open(src, encoding='utf-8'))
    found = check(spec)
    report(found)
    if '--fix' in args:
        out = args[args.index('--fix') + 1]
        n = fix(found)
        print('FIXED', n)
        if n:
            from ..core import build as core_build
            core_build.resolve_hang(spec)
        json.dump(spec, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('SPEC WRITTEN', out)


if __name__ == '__main__':
    main(sys.argv[1:])
