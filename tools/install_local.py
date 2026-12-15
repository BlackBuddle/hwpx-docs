"""Portable local installer and skill packager for hwpx-docs.

Supports:
  - Antigravity & Codex local plugin install (`--target antigravity|codex|all`)
  - Meta Muse Linux VM custom skill install (`--target muse`) [field-tested]
  - Claude Duet self-contained skill ZIP packager (`--target duet`) [spec-based, untested]
  - Pickle Agent Skills folder/ZIP export (`--target pickle`) [spec-based, untested]

Usage:
  python tools/install_local.py --target all --dry-run
  python tools/install_local.py --target antigravity [--antigravity-dir <dir>]
  python tools/install_local.py --target codex [--with-forms] [--with-privacy]
  python tools/install_local.py --target muse [--skills-dir <dir>] [--standalone]
  python tools/install_local.py --target duet [--zip-out <file.zip>]
  python tools/install_local.py --target pickle [--skills-dir <dir> [--standalone] | --zip-out <file.zip>]

Stdlib-only. Never edits ~/.gemini/config/config.json.
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

IGNORE_PATTERNS = ("__pycache__", "*.pyc", ".git")
CLOUD_VM_SKILL_REL = Path("adapters") / "cloud-vm" / "hwpx-docs" / "SKILL.md"
RUNTIME_EXCLUDED_PARTS = frozenset({"fixtures", "__pycache__", ".git"})
RUNTIME_SUBDIRS = (
    "lib",
    "presets",
    "templates",
    "docs",
    os.path.join("skills", "gongmun-style", "references"),
)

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


def default_muse_skills_dir() -> Path:
    return Path.home() / "workspace" / "custom-skills"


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


def _cloud_skill_src(source: Path) -> Path:
    skill_md = source / CLOUD_VM_SKILL_REL
    if not skill_md.is_file():
        raise FileNotFoundError(f"missing cloud-vm SKILL.md: {skill_md}")
    return skill_md


def _iter_standalone_runtime(source: Path):
    """Yield (src_file, rel_posix_path) for self-contained CLI runtime files (no fixtures/caches)."""
    for rel_dir in RUNTIME_SUBDIRS:
        base = source / rel_dir
        if not base.is_dir():
            raise FileNotFoundError(f"missing runtime directory: {base}")
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(source)
            if any(part in RUNTIME_EXCLUDED_PARTS for part in rel.parts):
                continue
            if path.suffix in (".pyc", ".pyo"):
                continue
            yield path, rel.as_posix()


def install_skill_dir(
    source: Path,
    dest_skills_dir: Path,
    standalone: bool,
    label: str,
    dry_run: bool,
) -> None:
    """Install the portable cloud-vm skill into <dest_skills_dir>/hwpx-docs/."""
    skill_src = _cloud_skill_src(source)
    target_dir = dest_skills_dir / "hwpx-docs"
    runtime_files = list(_iter_standalone_runtime(source)) if standalone else []

    if dry_run:
        mode = f"standalone ({len(runtime_files) + 1} files)" if standalone else "lightweight (SKILL.md only)"
        print(f"[dry-run] install {label} skill ({mode}) -> {target_dir}")
        return

    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(skill_src, target_dir / "SKILL.md")
    for src_file, rel_posix in runtime_files:
        dst_file = target_dir / Path(*rel_posix.split("/"))
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    mode = f"standalone ({len(runtime_files) + 1} files)" if standalone else "lightweight"
    print(f"Installed {label} skill ({mode}) -> {target_dir}")


def pack_skill_zip(source: Path, zip_out: Path, label: str, dry_run: bool) -> None:
    """Create a self-contained Agent Skills ZIP with single top-level folder `hwpx-docs/`."""
    skill_src = _cloud_skill_src(source)
    runtime_files = list(_iter_standalone_runtime(source))

    if dry_run:
        print(f"[dry-run] pack {label} skill zip ({len(runtime_files) + 1} files) -> {zip_out}")
        return

    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(skill_src, "hwpx-docs/SKILL.md")
        for src_file, rel_posix in runtime_files:
            zf.write(src_file, f"hwpx-docs/{rel_posix}")

    size_kb = zip_out.stat().st_size / 1024.0
    print(f"Packed {label} skill zip ({len(runtime_files) + 1} files, {size_kb:.1f} KB) -> {zip_out}")


def install_muse(source: Path, skills_dir: Path | None, standalone: bool, dry_run: bool) -> None:
    """Install the Meta Muse Linux VM custom skill into ~/workspace/custom-skills/hwpx-docs/."""
    dest = (skills_dir or default_muse_skills_dir()).expanduser().resolve()
    install_skill_dir(source, dest, standalone=standalone, label="Meta Muse", dry_run=dry_run)
    if not standalone:
        print("Note: lightweight install expects the repo at ~/workspace/tools/hwpx-docs (or HWPX_DOCS_ROOT).")


def install_duet(source: Path, zip_out: Path | None, dry_run: bool) -> None:
    """Package a self-contained Claude.ai / Claude Duet Custom Skill ZIP (spec-based, untested)."""
    dest_zip = (zip_out or Path.cwd() / "hwpx-docs-duet-skill.zip").expanduser().resolve()
    pack_skill_zip(source, dest_zip, label="Claude Duet", dry_run=dry_run)
    print("Upload the ZIP in claude.ai -> Customize -> Skills (spec-based, not yet field-tested on Claude Duet).")


def install_pickle(
    source: Path,
    skills_dir: Path | None,
    zip_out: Path | None,
    standalone: bool,
    dry_run: bool,
) -> None:
    """Install or package the portable Agent Skill for Pickle (spec-based, untested)."""
    if skills_dir is not None and zip_out is None:
        dest = skills_dir.expanduser().resolve()
        install_skill_dir(source, dest, standalone=standalone, label="Pickle", dry_run=dry_run)
    else:
        dest_zip = (zip_out or Path.cwd() / "hwpx-docs-pickle-skill.zip").expanduser().resolve()
        pack_skill_zip(source, dest_zip, label="Pickle", dry_run=dry_run)
    print("Note: Pickle support follows the open Agent Skills (SKILL.md) standard and is not yet field-tested.")


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Install hwpx-docs locally (Antigravity, Codex, Meta Muse) or pack a skill ZIP (Claude Duet, Pickle)."
    )
    p.add_argument(
        "--target",
        choices=("antigravity", "codex", "all", "muse", "duet", "pickle"),
        default="all",
        help="Target platform: antigravity, codex, all (antigravity+codex), muse, duet, or pickle.",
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
        "--skills-dir",
        type=Path,
        default=None,
        help="Target custom-skills root for muse (default: ~/workspace/custom-skills) or pickle folder install.",
    )
    p.add_argument(
        "--zip-out",
        type=Path,
        default=None,
        help="Output .zip path for duet (default: ./hwpx-docs-duet-skill.zip) or pickle (default: ./hwpx-docs-pickle-skill.zip).",
    )
    p.add_argument(
        "--standalone",
        action="store_true",
        help="Include self-contained CLI runtime (lib/presets/templates/docs) in muse or pickle folder installs.",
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
        if args.target == "muse":
            install_muse(source, args.skills_dir, standalone=args.standalone, dry_run=args.dry_run)
        if args.target == "duet":
            install_duet(source, args.zip_out, dry_run=args.dry_run)
        if args.target == "pickle":
            install_pickle(source, args.skills_dir, args.zip_out, standalone=args.standalone, dry_run=args.dry_run)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
