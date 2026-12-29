"""The tests use the invented example in tests/example, and never the data of the person who uses this repository."""
import os
import sys
from pathlib import Path

if sys.version_info < (3, 12):
    raise SystemExit("The tests need Python 3.12 or newer, and this is Python " + sys.version.split()[0] + ". AGENTS.md says how to set it up.")

TESTS = Path(__file__).resolve().parent
os.environ["PHD_SEARCH_HOME"] = str(TESTS / "example")
sys.path[:0] = [str(TESTS), str(TESTS.parent / "scripts")]
