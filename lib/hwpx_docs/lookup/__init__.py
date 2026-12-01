"""lookup: targeted low-token search across docs/spec.md, rules.md, gongmun references, and hd commands.

  hd lookup spec <query> [--limit 15]
  hd lookup rule <query> [--limit 15]
  hd lookup gongmun <query> [--limit 15]
  hd lookup cmd [query] [--limit 20]
"""

COMMANDS = {
    'lookup': ('cli', [], 'spec|rule|gongmun|cmd <query> [--limit N]  targeted doc/rule lookup (low-token)'),
}


def selftest():
    from . import cli
    cli.selftest()
