"""Portable local installer for hwpx-docs across Antigravity and Codex.

Usage:
  python tools/install_local.py --target all --dry-run
  python tools/install_local.py --target antigravity [--antigravity-dir <dir>]
  python tools/install_local.py --target codex [--with-forms] [--with-privacy]

Stdlib-only. Never edits ~/.gemini/config/config.json.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

IGNORE_PATTERNS = ("__pycache__", "*.pyc", ".git")

ANTIGRAVITY_BUNDLES = (
    (
        "hwpx-docs",
        ".",
        ("plugin.json", "assets", "skills", "lib", "docs", "presets", "templates"),
    ),
    (
        "hwpx-docs-forms",
        os.path.join("addons", "hwpx-docs-forms"),
        ("plugin.json", "assets", "skills", "packs", "scripts"),
    ),
    (
        "hwpx-docs-privacy",
        os.path.join("addons", "hwpx-docs-privacy"),
        ("plugin.json", "assets", "skills", "hooks.json", "hwpx-addon.json", "packs", "scripts"),
    ),
)


def default_antigravity_dir() -> Path:
    return Path.home() / ".gemini" / "config" / "plugins"


def default_source_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _copy_item(src: Path, dst: Path, dry_run: bool) -> None:
    if not src.exists():
        raise FileNotFoundError(f"missing source item: {src}")
    if dry_run:
        kind = "dir " if src.is_dir() else "file"
        print(f"[dry-run] copy {kind} {src} -> {dst}")
        return
    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*IGNORE_PATTERNS))
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def install_antigravity(source: Path, dest_root: Path, dry_run: bool) -> None:
    """Copy clean, self-contained plugin directories into dest_root without touching config.json."""
    print(f"Target Antigravity plugins dir: {dest_root}")
    if not dry_run:
        dest_root.mkdir(parents=True, exist_ok=True)

    for plugin_name, rel_src, items in ANTIGRAVITY_BUNDLES:
        src_dir = (source / rel_src).resolve()
        dst_dir = dest_root / plugin_name
        if not src_dir.is_dir():
            raise FileNotFoundError(f"missing bundle source directory: {src_dir}")
        if not dry_run:
            dst_dir.mkdir(parents=True, exist_ok=True)
        else:
            print(f"[dry-run] ensure dir {dst_dir}")
        for item in items:
            _copy_item(src_dir / item, dst_dir / item, dry_run=dry_run)
        if not dry_run:
            print(f"Installed {plugin_name} -> {dst_dir}")


def _run_cmd(cmd: list[str], dry_run: bool) -> None:
    printable = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    if dry_run:
        print(f"[dry-run] run: {printable}")
        return
    print(f"Running: {printable}")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"command failed ({res.returncode}): {printable}")


def install_codex(source: Path, with_forms: bool, with_privacy: bool, dry_run: bool) -> None:
    """Register the local marketplace and install hwpx-docs (and optional add-ons) via codex CLI."""
    codex_bin = shutil.which("codex")
    if not codex_bin:
        if dry_run:
            codex_bin = "codex"
        else:
            raise FileNotFoundError("`codex` CLI was not found on PATH")

    marketplace_manifest = source / ".agents" / "plugins" / "marketplace.json"
    if not marketplace_manifest.is_file():
        raise FileNotFoundError(f"missing Codex marketplace manifest: {marketplace_manifest}")

    _run_cmd([codex_bin, "plugin", "marketplace", "add", str(source)], dry_run=dry_run)
    _run_cmd([codex_bin, "plugin", "add", "hwpx-docs@blackbuddle"], dry_run=dry_run)
    if with_forms:
        _run_cmd([codex_bin, "plugin", "add", "hwpx-docs-forms@blackbuddle"], dry_run=dry_run)
    if with_privacy:
        _run_cmd([codex_bin, "plugin", "add", "hwpx-docs-privacy@blackbuddle"], dry_run=dry_run)


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Install hwpx-docs locally for Antigravity and/or Codex.")
    p.add_argument(
        "--target",
        choices=("antigravity", "codex", "all"),
        default="all",
        help="Target platform(s) to install to (default: all).",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without writing files or running codex commands.",
    )
    p.add_argument(
        "--antigravity-dir",
        type=Path,
        default=default_antigravity_dir(),
        help="Antigravity plugins directory (default: ~/.gemini/config/plugins).",
    )
    p.add_argument(
        "--source",
        type=Path,
        default=default_source_root(),
        help="Path to the hwpx-docs repository root (auto-detected by default).",
    )
    p.add_argument(
        "--with-forms",
        action="store_true",
        help="Also install hwpx-docs-forms on Codex.",
    )
    p.add_argument(
        "--with-privacy",
        action="store_true",
        help="Also install hwpx-docs-privacy on Codex (opt-in).",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    args = parse_args(sys.argv[1:] if argv is None else argv)
    source = args.source.resolve()
    if not (source / "lib" / "hd.py").is_file():
        print(f"error: {source} does not look like an hwpx-docs repo root (missing lib/hd.py)", file=sys.stderr)
        return 2

    try:
        if args.target in ("antigravity", "all"):
            install_antigravity(source, args.antigravity_dir.expanduser().resolve(), dry_run=args.dry_run)
        if args.target in ("codex", "all"):
            install_codex(source, with_forms=args.with_forms, with_privacy=args.with_privacy, dry_run=args.dry_run)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
