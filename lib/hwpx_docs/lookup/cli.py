"""`hd lookup spec|rule|gongmun|cmd`: targeted doc/rule/command lookup (low-token).

  hd lookup spec <query> [--limit 15]
  hd lookup rule <query> [--limit 15]
  hd lookup gongmun <query> [--limit 15]
  hd lookup cmd [query] [--limit 20]
"""
import ast
import glob
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))


def _parse_args(args, default_limit):
    if not args or args[0] in ('-h', '--help', 'help'):
        return None, [], default_limit, True if args else False
    kind = args[0]
    if kind not in ('spec', 'rule', 'gongmun', 'cmd'):
        raise ValueError(f'unknown lookup target: {kind}')
    limit = default_limit
    terms = []
    i = 1
    while i < len(args):
        a = args[i]
        if a == '--limit':
            if i + 1 >= len(args):
                raise ValueError('--limit needs a number')
            try:
                limit = int(args[i + 1])
            except ValueError:
                raise ValueError(f'invalid --limit: {args[i + 1]}') from None
            if limit <= 0:
                raise ValueError('--limit must be positive')
            i += 2
        elif a.startswith('--limit='):
            try:
                limit = int(a.split('=', 1)[1])
            except ValueError:
                raise ValueError(f'invalid --limit: {a}') from None
            if limit <= 0:
                raise ValueError('--limit must be positive')
            i += 1
        elif a.startswith('-'):
            raise ValueError(f'unknown option: {a}')
        else:
            terms.append(a)
            i += 1
    if kind != 'cmd' and not terms:
        raise ValueError(f'{kind} requires a <query>')
    return kind, terms, limit, False


def _snippet(line, terms, width=180):
    s = ' '.join(line.strip().split())
    if len(s) <= width:
        return s
    low = s.lower()
    pos = min((low.find(t) for t in terms if t in low), default=0)
    if pos < width // 2:
        return s[:width - 3].rstrip() + '...'
    start = max(0, pos - 40)
    end = min(len(s), start + width - 6)
    prefix = '...' if start > 0 else ''
    suffix = '...' if end < len(s) else ''
    return prefix + s[start:end].strip() + suffix


def _search_files(files, query_terms, limit):
    terms = [t.lower() for t in query_terms]
    phrase = ' '.join(terms)
    hits = []
    for path in files:
        if not os.path.isfile(path):
            continue
        rel = os.path.relpath(path, ROOT).replace('\\', '/')
        heading = ''
        with open(path, encoding='utf-8', errors='replace') as f:
            for lineno, raw in enumerate(f, 1):
                line = raw.rstrip('\r\n')
                stripped = line.strip()
                if re.match(r'^#{1,4}\s+', stripped):
                    heading = re.sub(r'^#+\s*', '', stripped)[:45]
                if not stripped or set(stripped) <= {'|', '-', ':', ' '}:
                    continue
                low = line.lower()
                hlow = heading.lower()
                if all(t in low or t in hlow for t in terms):
                    score = 0
                    if phrase in low:
                        score += 3
                    if all(t in low for t in terms):
                        score += 2
                    if stripped.startswith('|') and any(low.startswith(f'| {t}') or low.startswith(f'| `{t}') for t in terms):
                        score += 2
                    if stripped.startswith('#'):
                        score += 1
                    hits.append((score, rel, lineno, heading, _snippet(line, terms)))
    hits.sort(key=lambda x: (-x[0], x[1], x[2]))
    total = len(hits)
    shown = hits[:limit]
    for _, rel, lineno, heading, snip in shown:
        ctx = f' [{heading}]' if heading else ''
        print(f'{rel}:{lineno}{ctx}: {snip}')
    if total > limit:
        print(f'... ({total - limit} more hits; use --limit {total})')
    return total


def _module_doc(mod_name):
    rel_parts = mod_name.split('.')
    paths = [os.path.join(ROOT, 'lib', 'hwpx_docs', *rel_parts) + '.py']
    if len(rel_parts) >= 2 and rel_parts[-1] == 'cli':
        paths.append(os.path.join(ROOT, 'lib', 'hwpx_docs', rel_parts[0], '__init__.py'))
    docs = []
    for p in paths:
        if os.path.isfile(p):
            try:
                tree = ast.parse(open(p, encoding='utf-8').read())
                d = ast.get_docstring(tree)
                if d:
                    docs.append(d)
            except (OSError, SyntaxError):
                pass
    return '\n'.join(docs)


def _search_cmd(query_terms, limit):
    lib_dir = os.path.join(ROOT, 'lib')
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)
    import hd as hd_mod
    from ..core import registry

    entries = []
    for cmd, mod in hd_mod.COMMANDS.items():
        entries.append((cmd, mod, ''))
    for cmd, (mod, _, usage) in registry.commands().items():
        entries.append((cmd, mod, usage))
    entries.sort(key=lambda x: x[0])

    terms = [t.lower() for t in query_terms]
    hits = []
    for cmd, mod, usage in entries:
        doc = _module_doc(mod)
        doc_lines = [ln.strip() for ln in doc.splitlines() if ln.strip()]
        summary = usage or (doc_lines[0] if doc_lines else '')
        hay = f'{cmd} {mod} {usage}\n{doc}'.lower()
        if not terms or all(t in hay for t in terms):
            score = 0
            if terms:
                if any(t == cmd.lower() for t in terms):
                    score += 5
                elif any(t in cmd.lower() for t in terms):
                    score += 3
                if all(t in f'{cmd} {mod} {summary}'.lower() for t in terms):
                    score += 2
            matched_lines = [ln for ln in doc_lines if terms and any(t in ln.lower() for t in terms)][:2]
            if not matched_lines and doc_lines:
                matched_lines = [doc_lines[0]]
            hits.append((score, cmd, mod, summary, matched_lines))

    hits.sort(key=lambda x: (-x[0], x[1]))
    total = len(hits)
    for _, cmd, mod, summary, matched_lines in hits[:limit]:
        print(f'{cmd:<12} ({mod}) {summary}')
        if terms:
            for ln in matched_lines:
                if ln != summary:
                    print(f'  {ln[:160]}')
    if total > limit:
        print(f'... ({total - limit} more commands; use --limit {total})')
    return total


def main(args):
    default_limit = 20 if args and args[0] == 'cmd' else 15
    try:
        kind, terms, limit, is_help = _parse_args(args, default_limit)
    except ValueError as e:
        print(e)
        return 2
    if is_help or kind is None:
        print(__doc__)
        return 0 if is_help else 2

    if kind == 'spec':
        files = [os.path.join(ROOT, 'docs', 'spec.md')]
        total = _search_files(files, terms, limit)
    elif kind == 'rule':
        files = [os.path.join(ROOT, 'docs', 'rules.md')] + sorted(
            glob.glob(os.path.join(ROOT, 'lib', 'hwpx_docs', '*', 'rules.md'))
        )
        total = _search_files(files, terms, limit)
    elif kind == 'gongmun':
        files = sorted(glob.glob(os.path.join(ROOT, 'skills', 'gongmun-style', 'references', '*.md')))
        total = _search_files(files, terms, limit)
    else:
        total = _search_cmd(terms, limit)

    if total == 0:
        print('NO MATCH')
        return 1
    return 0


def selftest():
    import contextlib
    import io

    def call(a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(a)
        return rc, buf.getvalue()

    rc, out = call(['spec', 'dropcap'])
    assert rc == 0 and 'dropcap' in out, (rc, out)

    rc, out = call(['rule', 'TB11'])
    assert rc == 0 and 'TB11' in out, (rc, out)

    rc, out = call(['gongmun', '날짜'])
    assert rc == 0 and 'gongmun-style/references/' in out, (rc, out)

    rc, out = call(['cmd', 'pagefit'])
    assert rc == 0 and 'pagefit' in out, (rc, out)

    rc, out = call(['cmd'])
    assert rc == 0 and 'build' in out and 'lookup' in out, (rc, out)

    rc, out = call(['spec', 'zzz_no_such_lookup_match_999'])
    assert rc == 1 and 'NO MATCH' in out, (rc, out)

    rc, out = call(['spec'])
    assert rc == 2, (rc, out)

    print('LOOKUP SELFTEST PASS')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
