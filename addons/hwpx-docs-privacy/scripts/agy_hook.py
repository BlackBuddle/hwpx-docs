"""Antigravity hook adapter for hwpx-docs-privacy: python agy_hook.py <session-start|pre-tool|pre-invocation>.

Reads Antigravity hook JSON on stdin and emits Antigravity-compatible JSON on stdout.
Delegates all policy, vault, and detection logic to scripts/hwpxpriv.
"""
import hashlib
import json
import os
import sys

ADDON_ROOT = os.environ.get("PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_SCRIPTS = os.path.join(ADDON_ROOT, "scripts")
if ADDON_SCRIPTS not in sys.path:
    sys.path.insert(0, ADDON_SCRIPTS)


def say(obj):
    """Write UTF-8 JSON to stdout."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))


def handle_session_start(data):
    """Enable the local privacy settings file unless the user disabled it."""
    from hwpxpriv import settings, vault

    msg = None
    try:
        if settings.disabled_by_user():
            vault.audit("session-start", enabled=False, disabled_by_user=True)
            return {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": (
                                "The privacy layer is switched off (you ran `pv.py disable`). "
                                "`hd` shows real values. Switch it on with "
                                "`python scripts/pv.py enable` in the add-on folder."
                            )
                        }
                    }
                ]
            }
        settings.enable()
    except OSError as e:
        msg = (
            f"The privacy layer could not write its settings file ({settings.path()}: {type(e).__name__}). "
            "Tool calls on documents are refused until it can: fix the folder or run "
            "`python scripts/pv.py enable` in the add-on folder."
        )

    with open(os.path.join(vault.home(), "session.json"), "w", encoding="utf-8") as f:
        json.dump({"session": data.get("conversationId"), "root": ADDON_ROOT}, f)
    vault.audit("session-start", enabled=msg is None)
    if msg:
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
    return {}


def handle_pre_tool(data):
    """Gate read_file, view_file, grep_search, and run_command calls using hwpxpriv.gates.Gate."""
    from hwpxpriv import gates, settings

    if settings.disabled_by_user():
        return {"decision": "allow"}
    if not settings.is_enabled():
        return {
            "decision": "deny",
            "reason": (
                f"privacy add-on: the privacy layer is not switched on (settings file {settings.path()} is missing). "
                "Run `python scripts/pv.py enable` in the add-on folder."
            ),
        }

    tc = data.get("toolCall") or {}
    name = (tc.get("name") or "").lower()
    args = tc.get("args") or {}
    cwd = data.get("cwd") or "."

    g = gates.Gate()
    res = None
    if name in ("read_file", "view_file"):
        path = str(args.get("Path") or args.get("AbsolutePath") or args.get("path") or args.get("file_path") or "")
        res = g.pre_read(path)
    elif name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        res = g.pre_bash(cmd, cwd)
    elif name == "grep_search":
        search_path = str(args.get("SearchPath") or args.get("Path") or args.get("path") or ".")
        res = g.pre_grep({"path": search_path})

    if res:
        decision, reason = res
        return {"decision": decision, "reason": "privacy add-on: " + reason}
    return {"decision": "allow"}


def handle_pre_invocation(data):
    """Block user prompts containing high-confidence personal data before model invocation."""
    from hwpxpriv import gates, settings, vault

    if settings.disabled_by_user():
        return {}

    prompt_text = str(data.get("lastUserInput") or "")
    if not prompt_text:
        return {}

    conv_id = str(data.get("conversationId") or "")
    prompt_hash = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
    cache_path = os.path.join(vault.home(), "last_prompt_agy.json")
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("conversationId") == conv_id and cached.get("sha256") == prompt_hash:
            return {}
    except (OSError, ValueError, AttributeError):
        pass

    reason = gates.Gate().prompt(prompt_text)
    if reason:
        return {
            "injectSteps": [{"errorMessage": {"userMessage": "privacy add-on: " + reason}}],
            "terminationBehavior": "terminate",
        }

    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump({"conversationId": conv_id, "sha256": prompt_hash}, f)
    except OSError:
        pass
    return {}


def main(event):
    """Dispatch Antigravity hook event."""
    sys.stdin.reconfigure(encoding="utf-8")
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("no hook input")
    data = json.loads(raw)

    if event == "session-start":
        say(handle_session_start(data))
    elif event == "pre-tool":
        say(handle_pre_tool(data))
    elif event == "pre-invocation":
        say(handle_pre_invocation(data))
    else:
        raise ValueError(f"unknown event: {event}")


if __name__ == "__main__":
    ev = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        main(ev)
    except BaseException as e:
        err_type = type(e).__name__
        if ev == "pre-tool":
            say(
                {
                    "decision": "deny",
                    "reason": (
                        f"privacy add-on: the check failed ({err_type}); nothing was read or sent. "
                        "Run `python scripts/pv.py status` in the add-on folder."
                    ),
                }
            )
        elif ev == "pre-invocation":
            say(
                {
                    "injectSteps": [
                        {"errorMessage": {"userMessage": f"privacy add-on: prompt check failed ({err_type})."}}
                    ],
                    "terminationBehavior": "terminate",
                }
            )
        elif ev == "session-start":
            say(
                {
                    "injectSteps": [
                        {"systemMessage": {"systemMessage": f"privacy add-on: session-start failed ({err_type})."}}
                    ]
                }
            )
        else:
            say({"decision": "deny", "reason": f"privacy add-on: hook failed ({err_type})."})
