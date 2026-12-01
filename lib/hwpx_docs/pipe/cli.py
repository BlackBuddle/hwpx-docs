"""`hd pipe make|fill|run`: single-turn pipeline (no Hangul; privacy-filtered).

  hd pipe make <in.md|in.html|in.json> <out.hwpx|out.hwp> [--preset NAME] [--fallback] [--keep]
               [--pagefit minimal|readable|gongmun|none|<path>] [--preview DIR [--no-png] [--dpi 96]] [--spec OUT.json]
               [--no-page-num] [--quiet]
  hd pipe fill <in.hwpx|in.hwp> <out.hwpx|out.hwp> [--values FILE] [--set k=v ...] [--replace a=b ...]
               [--check ITEM ...] [--forbid WORD ...] [--mark MARK] [--allow-missing]
               [--preview DIR [--no-png] [--dpi 96]] [--quiet]
  hd pipe run <steps.json|->
"""
import copy
import html as html_mod
import json
import os
import re
import runpy
import shutil
import sys
import warnings

from ..core import tmpdir
from ..core.units import SpecError

VALUE_FLAGS = {'--preset', '--pagefit', '--preview', '--dpi', '--spec', '--values', '--set', '--replace', '--check',
               '--forbid', '--require', '--mark'}
BOOL_FLAGS = {'--fallback', '--keep', '--no-png', '--no-page-num', '--quiet', '--allow-missing'}


def _normalize_spec(obj, notes):
    """Normalize common authoring slips: `padding` -> `pad`, string `gap` (e.g. '4pt') -> numeric pt."""
    if isinstance(obj, list):
        for x in obj:
            _normalize_spec(x, notes)
        return
    if not isinstance(obj, dict):
        return
    if 'padding' in obj:
        val = obj.pop('padding')
        if 'pad' not in obj:
            obj['pad'] = val
            notes.append('NORM padding -> pad')
    if isinstance(obj.get('gap'), str):
        raw = obj['gap'].strip().lower()
        m = re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*(?:pt)?', raw)
        if m:
            obj['gap'] = float(m.group(1))
            notes.append(f'NORM gap {raw!r} -> {obj["gap"]}')
    for v in obj.values():
        _normalize_spec(v, notes)


def _has_page_num_or_footer(spec):
    if spec.get('footer') or spec.get('page_number'):
        return True
    for sec in spec.get('sections') or ():
        if isinstance(sec, dict) and (sec.get('footer') or sec.get('page_number')):
            return True
    return False


def _parse(args, allowed_value, allowed_bool):
    pos, opts = [], {}
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith('--'):
            if '=' in a:
                flag, val = a.split('=', 1)
                if flag not in allowed_value:
                    raise ValueError(f'unknown option: {flag}')
                opts.setdefault(flag, []).append(val)
                i += 1
                continue
            if a in allowed_bool:
                opts[a] = True
                i += 1
                continue
            if a in allowed_value:
                if i + 1 >= len(args):
                    raise ValueError(f'{a} needs a value')
                opts.setdefault(a, []).append(args[i + 1])
                i += 2
                continue
            raise ValueError(f'unknown option: {a}')
        pos.append(a)
        i += 1
    return pos, opts


def _parse_dpi(opts):
    if '--dpi' not in opts:
        return 96
    try:
        dpi = int(opts['--dpi'][-1])
    except ValueError:
        raise ValueError(f'invalid --dpi: {opts["--dpi"][-1]}') from None
    if dpi <= 0:
        raise ValueError(f'invalid --dpi: {dpi}')
    return dpi


def _preview_hwp(path, out_dir, dpi, no_png):
    from ..hwp5 import render as hwp5_render
    if not no_png:
        return hwp5_render.preview_files(path, out_dir, dpi=dpi)
    pages = hwp5_render.spec_pages(path, dpi)
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    svgs = []
    for n, (_, _, svg) in enumerate(pages, 1):
        p = os.path.join(out_dir, f'{stem}_p{n}.svg')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(svg)
        svgs.append(p)
    csp = ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data: file:; '
           'style-src \'unsafe-inline\'; font-src file: data:">')
    page = os.path.join(out_dir, stem + '_preview.html')
    with open(page, 'w', encoding='utf-8') as f:
        f.write('<!doctype html><html><head><meta charset="utf-8">' + csp + f'<title>{html_mod.escape(stem)}</title>'
                '<style>html,body{margin:0;padding:0}svg{break-after:page}svg:last-child{break-after:auto}</style>'
                '</head><body>' + '\n'.join(svg for _, _, svg in pages) + '</body></html>')
    return svgs


def cmd_make(args):
    try:
        pos, opts = _parse(args, {'--preset', '--pagefit', '--preview', '--dpi', '--spec'},
                           {'--fallback', '--keep', '--no-png', '--no-page-num', '--quiet'})
        dpi = _parse_dpi(opts)
    except ValueError as e:
        print(e)
        return 2
    if len(pos) != 2:
        print('usage: hd pipe make <in.md|in.html|in.json> <out.hwpx|out.hwp> [options]')
        return 2
    src, dst = pos
    if not os.path.isfile(src):
        print(f'input not found: {src}')
        return 2
    in_ext = os.path.splitext(src)[1].lower()
    out_ext = os.path.splitext(dst)[1].lower()
    if in_ext not in ('.md', '.html', '.htm', '.json'):
        print(f'unsupported input type: {src} (expected .md, .html, or .json)')
        return 2
    if out_ext not in ('.hwpx', '.hwp'):
        print(f'unsupported output type: {dst} (expected .hwpx or .hwp)')
        return 2

    preset = opts['--preset'][-1] if '--preset' in opts else None
    fallback = bool(opts.get('--fallback'))
    keep = bool(opts.get('--keep'))
    pagefit_ref = opts['--pagefit'][-1] if '--pagefit' in opts else None
    explicit_no_pagefit = isinstance(pagefit_ref, str) and pagefit_ref.strip().lower() in ('none', 'off')
    if explicit_no_pagefit:
        pagefit_ref = None
    preview_dir = opts['--preview'][-1] if '--preview' in opts else None
    no_png = bool(opts.get('--no-png'))
    spec_out = opts['--spec'][-1] if '--spec' in opts else None
    quiet = bool(opts.get('--quiet'))
    base_dir = os.path.dirname(os.path.abspath(src))
    if not keep and pagefit_ref is None and not explicit_no_pagefit and in_ext == '.md' and 'gongmun' in (preset or 'report-gongmun').lower():
        pagefit_ref = 'gongmun'
        if not quiet:
            print('AUTO PAGEFIT gongmun')

    if in_ext == '.md':
        from ..text import markdown
        markdown.load_preset(preset or 'report-gongmun')
        if preset:
            miss = markdown.check_preset()
            if miss:
                print(f'PRESET "{markdown.P.name}" IS NOT COMPLETE:', ', '.join(miss))
                return 2
        fixed = None if keep else []
        with open(src, encoding='utf-8') as f:
            md_text = f.read()
        s, unmapped = markdown.spec(md_text, fallback=fallback, base_dir=base_dir,
                                    log=(lambda m: None) if quiet else print, fit=fixed)
        if not quiet:
            for where, what, hint in fixed or []:
                print(f'RD14 {where}: {what} -> {hint} (fixed)')
        if s is None:
            for n, el, text in unmapped:
                print(f'UNMAPPED line {n}: {markdown.WHAT[el]}: {text[:60]}')
            print(f'STOP: preset "{markdown.P.name}" has no style for these. Add them to its MAP (references/presets.md), '
                  'or rerun with --fallback')
            return 2
    elif in_ext in ('.html', '.htm'):
        from ..text import html_css
        with open(src, encoding='utf-8') as f:
            html_text = f.read()
        s, unsupported = html_css.convert(html_text)
        if not quiet:
            for k, n in sorted(unsupported.items()):
                print(f'UNSUPPORTED {k} ({n})')
    else:
        with open(src, encoding='utf-8') as f:
            s = json.load(f)

    norm_notes = []
    _normalize_spec(s, norm_notes)
    if not quiet and norm_notes:
        for note in dict.fromkeys(norm_notes):
            print(note)

    from ..core import build as core_build
    from ..check import readability
    if keep:
        readability_fixed = 0
        if not quiet:
            readability.report_only(s)
    else:
        defs = s.setdefault('defaults', {})
        if isinstance(defs, dict) and 'widow' not in defs:
            defs['widow'] = True
        found = readability.check(s)
        if not quiet:
            readability.report(found)
        readability_fixed = readability.fix(found)
        if readability_fixed:
            core_build.resolve_hang(s)

    from ..core.units import HU_PER, quad

    def _norm_units(obj):
        if isinstance(obj, list):
            for x in obj:
                _norm_units(x)
        elif isinstance(obj, dict):
            if obj.get('pad') is not None:
                obj['pad'] = [round(x / HU_PER['mm'], 4) for x in quad(obj['pad'])]
            if 'table' in obj and isinstance(obj['table'], dict) and obj['table'].get('margin') is not None:
                obj['table']['margin'] = [round(x / HU_PER['mm'], 4) for x in quad(obj['table']['margin'])]
            for v in obj.values():
                _norm_units(v)

    pagefit_changes = 0
    if pagefit_ref:
        from ..pagefit import fix as pf_fix, profile as pf_profile
        from ..table import inline as table_inline

        _norm_units(s)
        table_inline.resolve(s)
        try:
            prof = pf_profile.load(pagefit_ref)
        except ValueError as e:
            print(e)
            return 2
        pf_log = pf_fix.fix(s, base_dir, profile=prof)
        pagefit_changes = len(pf_log)
        if not quiet:
            for line in pf_log:
                print(line)

    need_pnum = not keep and not opts.get('--no-page-num') and not _has_page_num_or_footer(s)
    need_fill_warn = not keep and not quiet
    if need_pnum or need_fill_warn:
        from ..pagefit import model as pf_model
        probe = s
        if not pagefit_ref:
            probe = copy.deepcopy(s)
            _norm_units(probe)
        pgs = pf_model.pages(probe, base_dir)
        if need_pnum and len(pgs) >= 2:
            s['page_number'] = {'pos': 'bottom_center', 'format': 'digit', 'side': '-'}
            if not quiet:
                print('AUTO PAGE_NUMBER bottom_center (2+ pages)')
        if need_fill_warn and len(pgs) >= 2:
            for p in pgs[:-1]:
                if not p.skipped and p.fill * 100 < 85:
                    tip = 'check large trailing gap' if pagefit_ref == 'gongmun' else 'rerun with --pagefit gongmun'
                    print(f'PAGEFIT WARN p{p.no}: fill {p.fill * 100:.0f}% (free {p.free:.0f} mm) — {tip}')

    if spec_out:
        sp_parent = os.path.dirname(os.path.abspath(spec_out))
        if sp_parent:
            os.makedirs(sp_parent, exist_ok=True)
        with open(spec_out, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False, indent=1)

    from ..core import build as core_build
    out_parent = os.path.dirname(os.path.abspath(dst))
    if out_parent:
        os.makedirs(out_parent, exist_ok=True)

    if out_ext == '.hwp':
        tmp = tmpdir.mkdtemp('hwpx_pipe_make_')
        try:
            tmp_hwpx = os.path.join(tmp, os.path.splitext(os.path.basename(dst))[0] + '.hwpx')
            core_build.write(s, tmp_hwpx, base=base_dir)
            from ..hwp5 import build as hwp5_build
            rc = hwp5_build.main(['fromhwpx', tmp_hwpx, dst])
            if rc:
                return rc
            if preview_dir:
                from ..preview import output as prev_output
                prev_output.render_files(tmp_hwpx, preview_dir, dpi=dpi, png=not no_png)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        core_build.write(s, dst, base=base_dir)
        if preview_dir:
            from ..preview import output as prev_output
            prev_output.render_files(dst, preview_dir, dpi=dpi, png=not no_png)

    print(f'PIPE MAKE OK {dst} readability_fixed={readability_fixed} pagefit_changes={pagefit_changes} '
          f'preview={preview_dir or "none"}')
    return 0


def _fill_hwpx(src, dst, opts, quiet):
    from ..edit import edit as hwpx_edit, guard as hwpx_guard
    doc = hwpx_edit.Doc(src)
    values = {}
    for vf in opts.get('--values', []):
        with open(vf, encoding='utf-8') as f:
            values.update(json.load(f))
    for kv in opts.get('--set', []):
        k, _, v = kv.partition('=')
        values[k] = v.replace('\\n', '\n')
    missing = doc.fill(values) if values else []
    for kv in opts.get('--replace', []):
        old, _, new = kv.partition('=')
        cnt = doc.replace(old, new)
        if not quiet:
            print('REPLACED', cnt, repr(old))
    mark = opts['--mark'][-1] if '--mark' in opts else '☑'
    for lab in opts.get('--check', []):
        if not doc.check(lab, mark):
            missing.append(f'check:{lab}')
    for k in missing:
        print('UNMATCHED', k)
    if missing and not opts.get('--allow-missing'):
        print('STOP: nothing written (use --allow-missing to write anyway)')
        return 2
    doc.save(dst)
    if not quiet:
        print('EDITED', len(doc.changed), 'section(s) ->', dst)
    fails = hwpx_guard.report(src, dst, forbid=opts.get('--forbid', []), require=opts.get('--require', []),
                              out=(lambda s: None) if quiet else print)
    return 1 if fails else 0


def _fill_hwp(src, dst, opts, quiet):
    from ..hwp5 import cli as hwp5_cli, guard as hwp5_guard
    edit_args = ['edit', src, dst]
    for vf in opts.get('--values', []):
        edit_args += ['--values', vf]
    for kv in opts.get('--set', []):
        edit_args += ['--set', kv]
    for kv in opts.get('--replace', []):
        edit_args += ['--replace', kv]
    for lab in opts.get('--check', []):
        edit_args += ['--check', lab]
    if '--mark' in opts:
        edit_args += ['--mark', opts['--mark'][-1]]
    if opts.get('--allow-missing'):
        edit_args.append('--allow-missing')
    rc = hwp5_cli.main(edit_args)
    if rc:
        return rc
    fails = hwp5_guard.report(src, dst, forbid=opts.get('--forbid', []), require=opts.get('--require', []),
                              out=(lambda s: None) if quiet else print)
    return 1 if fails else 0


def cmd_fill(args):
    try:
        pos, opts = _parse(args, {'--values', '--set', '--replace', '--check', '--forbid', '--require', '--mark',
                                  '--preview', '--dpi'},
                           {'--allow-missing', '--no-png', '--quiet'})
        dpi = _parse_dpi(opts)
    except ValueError as e:
        print(e)
        return 2
    if len(pos) != 2:
        print('usage: hd pipe fill <in.hwpx|in.hwp> <out.hwpx|out.hwp> [options]')
        return 2
    src, dst = pos
    if not os.path.isfile(src):
        print(f'input not found: {src}')
        return 2
    in_ext = os.path.splitext(src)[1].lower()
    out_ext = os.path.splitext(dst)[1].lower()
    if in_ext not in ('.hwpx', '.hwp') or out_ext not in ('.hwpx', '.hwp'):
        print('supported formats for fill: .hwpx and .hwp')
        return 2
    if os.path.abspath(src) == os.path.abspath(dst):
        print('NOT WRITTEN: write to a new file (the original is the guard reference)')
        return 2

    preview_dir = opts['--preview'][-1] if '--preview' in opts else None
    no_png = bool(opts.get('--no-png'))
    quiet = bool(opts.get('--quiet'))
    out_parent = os.path.dirname(os.path.abspath(dst))
    if out_parent:
        os.makedirs(out_parent, exist_ok=True)

    if in_ext == '.hwpx' and out_ext == '.hwpx':
        rc = _fill_hwpx(src, dst, opts, quiet)
        if rc:
            return rc
        if preview_dir:
            from ..preview import output as prev_output
            prev_output.render_files(dst, preview_dir, dpi=dpi, png=not no_png)
    elif in_ext == '.hwp' and out_ext == '.hwp':
        rc = _fill_hwp(src, dst, opts, quiet)
        if rc:
            return rc
        if preview_dir:
            _preview_hwp(dst, preview_dir, dpi, no_png)
    else:
        tmp = tmpdir.mkdtemp('hwpx_pipe_fill_')
        try:
            stem = os.path.splitext(os.path.basename(dst))[0]
            work_src = src
            if in_ext == '.hwp':
                from ..hwp5 import owpml
                work_src = os.path.join(tmp, 'in.hwpx')
                owpml.convert(src, work_src)
            work_dst = dst if out_ext == '.hwpx' else os.path.join(tmp, stem + '.hwpx')
            rc = _fill_hwpx(work_src, work_dst, opts, quiet)
            if rc:
                return rc
            if out_ext == '.hwp':
                from ..hwp5 import build as hwp5_build
                rc = hwp5_build.main(['fromhwpx', work_dst, dst])
                if rc:
                    return rc
            if preview_dir:
                from ..preview import output as prev_output
                prev_output.render_files(work_dst, preview_dir, dpi=dpi, png=not no_png)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print(f'PIPE FILL OK {dst} preview={preview_dir or "none"}')
    return 0


def _load_hd():
    lib_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)
    import hd as hd_mod
    return hd_mod


def _run_hd_cmd(argv, found, hd_mod, protect, SpecError):
    mod, pre, _ = found.get(argv[0]) or (hd_mod.COMMANDS.get(argv[0]), [], '')
    old_argv = sys.argv
    sys.argv = [f'hd {argv[0]}'] + list(pre) + list(argv[1:])
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', category=RuntimeWarning, module='runpy')
            runpy.run_module(f'hwpx_docs.{mod}', run_name='__main__', alter_sys=True)
    except SystemExit as e:
        if e.code is None:
            return 0
        return e.code if isinstance(e.code, int) else 1
    except protect.ProtectedDocument as e:
        print(e)
        return protect.EXIT_CODE
    except SpecError as e:
        print(e)
        return 2
    finally:
        sys.argv = old_argv
    return 0


def cmd_run(args):
    if len(args) != 1:
        print('usage: hd pipe run <steps.json|->')
        return 2
    src = args[0]
    try:
        if src == '-':
            steps = json.load(sys.stdin)
        else:
            with open(src, encoding='utf-8') as f:
                steps = json.load(f)
    except (OSError, ValueError) as e:
        print(f'cannot read steps: {e}')
        return 2
    if not isinstance(steps, list) or any(not isinstance(st, list) or not st or any(not isinstance(a, str) for a in st) for st in steps):
        print('steps.json must be a JSON list of non-empty string lists')
        return 2

    from ..core import addons, protect, registry
    hd_mod = _load_hd()
    found = registry.commands()
    valid = set(found) | set(hd_mod.COMMANDS)
    for i, st in enumerate(steps, 1):
        cmd = st[0]
        if cmd == 'pipe':
            print(f'STEP {i}/{len(steps)} REJECTED: recursive "pipe" step is not allowed')
            return 2
        if cmd not in valid:
            print(f'STEP {i}/{len(steps)} UNKNOWN COMMAND: {cmd}')
            return 2

    total = len(steps)
    for i, st in enumerate(steps, 1):
        cmd = st[0]
        step_argv, step_finish, add_rc = addons.attach(list(st))
        try:
            if add_rc:
                print(f'STEP {i}/{total} FAIL {cmd} (exit {add_rc})')
                return add_rc
            dispatched = hd_mod.hwp_dispatch(step_argv)
            if hd_mod.hwp_via(dispatched):
                rc = hd_mod.hwp_route(dispatched, lambda a: _run_hd_cmd(a, found, hd_mod, protect, SpecError))
            else:
                rc = _run_hd_cmd(dispatched, found, hd_mod, protect, SpecError)
        except BaseException as e:
            if step_finish:
                rc = addons.report(e)
            else:
                raise
        finally:
            if step_finish:
                step_finish()
        if rc:
            print(f'STEP {i}/{total} FAIL {cmd} (exit {rc})')
            return rc
        print(f'STEP {i}/{total} OK {cmd}')
    return 0


def selftest():
    import contextlib
    import io
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
    plan_md = os.path.join(root, 'examples', 'plan-workflow', 'plan.md')
    form_hwpx = os.path.join(root, 'examples', 'application-form', 'form.hwpx')
    d = tmpdir.mkdtemp('hwpx_docs_pipe_')
    try:
        # 1. pipe make with pagefit + preview --no-png
        out_hwpx = os.path.join(d, 'plan.hwpx')
        prev_dir = os.path.join(d, 'prev')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['make', plan_md, out_hwpx, '--pagefit', 'readable', '--preview', prev_dir, '--no-png'])
        out = buf.getvalue()
        assert rc == 0 and 'PIPE MAKE OK' in out, (rc, out)
        assert os.path.isfile(out_hwpx), out_hwpx
        assert os.path.isfile(os.path.join(prev_dir, 'plan_p1.svg')), os.listdir(prev_dir)
        assert os.path.isfile(os.path.join(prev_dir, 'plan_preview.html')), os.listdir(prev_dir)

        # 2. pipe fill
        filled_hwpx = os.path.join(d, 'filled.hwpx')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['fill', form_hwpx, filled_hwpx, '--set', '성명=홍길동'])
        out = buf.getvalue()
        assert rc == 0 and 'PIPE FILL OK' in out, (rc, out)
        assert os.path.isfile(filled_hwpx), filled_hwpx

        # 3. pipe run (2-step batch + failing step stop + recursive pipe rejected)
        steps_ok = os.path.join(d, 'steps_ok.json')
        out_json = os.path.join(d, 'filled.json')
        prev_fill = os.path.join(d, 'prev_fill')
        with open(steps_ok, 'w', encoding='utf-8') as f:
            json.dump([
                ['read', filled_hwpx, out_json],
                ['preview', filled_hwpx, prev_fill, '--no-png'],
            ], f, ensure_ascii=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['run', steps_ok])
        out = buf.getvalue()
        assert rc == 0 and 'STEP 1/2 OK read' in out and 'STEP 2/2 OK preview' in out, (rc, out)
        assert os.path.isfile(out_json) and os.path.isfile(os.path.join(prev_fill, 'filled_p1.svg'))

        steps_fail = os.path.join(d, 'steps_fail.json')
        never_json = os.path.join(d, 'never.json')
        with open(steps_fail, 'w', encoding='utf-8') as f:
            json.dump([
                ['guard', form_hwpx, filled_hwpx, '--forbid', '홍길동'],
                ['read', filled_hwpx, never_json],
            ], f, ensure_ascii=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['run', steps_fail])
        out = buf.getvalue()
        assert rc != 0 and 'STEP 1/2 FAIL guard' in out and not os.path.exists(never_json), (rc, out)

        steps_rec = os.path.join(d, 'steps_rec.json')
        with open(steps_rec, 'w', encoding='utf-8') as f:
            json.dump([['pipe', 'run', steps_ok]], f)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['run', steps_rec])
        assert rc == 2 and 'REJECTED' in buf.getvalue(), (rc, buf.getvalue())

        # 4. _normalize_spec (padding -> pad, "4pt" -> 4.0) + default widow + 2+ page auto page_number
        norm_json = os.path.join(d, 'norm.json')
        norm_spec_out = os.path.join(d, 'norm_out.json')
        norm_hwpx = os.path.join(d, 'norm.hwpx')
        with open(norm_json, 'w', encoding='utf-8') as f:
            json.dump({
                'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20, 'top': 20, 'bottom': 15}},
                'body': [{'gap': '4pt'}, {'table': {'cols': [170], 'rows': [[{'p': '셀', 'padding': [3, 3, 2, 2]}]]}}]
                        + [{'p': f'문단 {i} ' + '가나다라마바사아자차카타파하 ' * 5} for i in range(28)],
            }, f, ensure_ascii=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['make', norm_json, norm_hwpx, '--spec', norm_spec_out])
        assert rc == 0, (rc, buf.getvalue())
        ns = json.load(open(norm_spec_out, encoding='utf-8'))
        assert ns['defaults'].get('widow') is True, ns.get('defaults')
        assert ns['body'][0]['gap'] == 4.0, ns['body'][0]
        assert ns['body'][1]['table']['rows'][0][0].get('pad') == [3, 3, 2, 2]
        assert 'padding' not in ns['body'][1]['table']['rows'][0][0]
        assert ns.get('page_number', {}).get('pos') == 'bottom_center', ns.get('page_number')

        # 5. auto gongmun pagefit for report-gongmun md + --pagefit none opt-out + <85% fill PAGEFIT WARN
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['make', plan_md, os.path.join(d, 'auto_gm.hwpx')])
        assert rc == 0 and 'AUTO PAGEFIT gongmun' in buf.getvalue(), (rc, buf.getvalue())

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['make', plan_md, os.path.join(d, 'no_pf.hwpx'), '--pagefit', 'none'])
        assert rc == 0 and 'AUTO PAGEFIT gongmun' not in buf.getvalue(), (rc, buf.getvalue())

        gap_json = os.path.join(d, 'gap_warn.json')
        gap_hwpx = os.path.join(d, 'gap_warn.hwpx')
        with open(gap_json, 'w', encoding='utf-8') as f:
            json.dump({
                'page': {'size': 'A4', 'margin': {'left': 20, 'right': 20, 'top': 20, 'bottom': 15}},
                'body': [
                    {'p': '첫 문단입니다. ' * 5},
                    {'p': '둘째 문단입니다. ' * 5},
                    {'p': '강제 쪽 나눔 뒤 문단입니다. ' * 5, 'page_break': True},
                ],
            }, f, ensure_ascii=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['make', gap_json, gap_hwpx])
        assert rc == 0 and 'PAGEFIT WARN p1:' in buf.getvalue(), (rc, buf.getvalue())
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('PIPE SELFTEST PASS')


def main(args):
    if not args or args[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0 if args else 2
    if args[0] == '--selftest':
        selftest()
        return 0
    sub, rest = args[0], args[1:]
    if sub == 'make':
        return cmd_make(rest)
    if sub == 'fill':
        return cmd_fill(rest)
    if sub == 'run':
        return cmd_run(rest)
    print(f'unknown pipe subcommand: {sub}\n{__doc__}')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
