"""Which input box contents count as unsubmitted text. Usage: python3 scripts/test/test_pending_input.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tmux_io as tx

CASES = [  # raw prompt line as captured with `capture-pane -e`, unsubmitted text
    ('\x1b[39m❯\xa0\x1b[2mTry "edit <filepath> to…"\x1b[0m', ""),
    ('\x1b[39m❯\xa0\x1b[7mT\x1b[0;2mry\x1b[0m \x1b[2m"fix\x1b[0m \x1b[2mlint\x1b[0m \x1b[2merrors"\x1b[0m', ""),
    ("\x1b[39m❯\xa0\x1b[7m \x1b[0m", ""),
    ("\x1b[39m❯\xa0hello\x1b[7m \x1b[0m", "hello"),
    ("\x1b[39m❯\xa0\x1b[7mh\x1b[0mello", "hello"),
]
for raw, expected in CASES:
    assert tx.pending_input([raw], ["❯"]) == expected, (raw, tx.pending_input([raw], ["❯"]))
print("PASSED")
