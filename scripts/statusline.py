"""Claude Code status line command: print the session id so the screen shows it."""
import json
import sys

print(json.load(sys.stdin)["session_id"])
