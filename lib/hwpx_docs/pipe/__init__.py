"""pipe: single-turn multi-step pipelines (make, fill, run) in one process.

  hd pipe make <in.md|in.html|in.json> <out.hwpx|out.hwp> [--preset NAME] [--fallback] [--keep]
               [--pagefit minimal|readable|<path>] [--preview DIR [--no-png] [--dpi 96]] [--spec OUT.json] [--quiet]
  hd pipe fill <in.hwpx|in.hwp> <out.hwpx|out.hwp> [--values FILE] [--set k=v ...] [--replace a=b ...]
               [--check ITEM ...] [--forbid WORD ...] [--preview DIR [--no-png] [--dpi 96]]
  hd pipe run <steps.json|->
"""

COMMANDS = {
    'pipe': ('cli', [], 'make|fill|run ...  single-turn pipeline (no Hangul; privacy-filtered)'),
}


def selftest():
    from . import cli
    cli.selftest()
