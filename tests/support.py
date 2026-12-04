# support.py: shared helpers for the test suite: paths, fenced environments, stand-in commands.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers shared by the tests.

Importing this module puts a folder of poison commands (tailscale, wl-copy,
xdg-open, pkexec, notify-send) first on this process's PATH: if any test
reaches one of them instead of a stand-in, the call is logged and
CheckedTestCase fails, and no real command runs. Every environment made here
also points HOME and the XDG folders into a temporary folder.
"""

import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
CLI = ROOT / "bin" / "tailscale-applet"
sys.path.insert(0, str(ROOT / "core"))

# Every command the core may run, which must never be the real one during a test.
GUARDED = ("tailscale", "wl-copy", "xdg-open", "pkexec", "notify-send")
XDG_NAMES = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR")

POISON = """#!/bin/sh
printf '%s\\n' "$(basename "$0") $*" >> "$(dirname "$0")/calls"
exit 99
"""

# A stand-in command: logs its name and arguments to $FAKE_LOG. It prints,
# waits and exits as the files next to it say; for each of out, sleep and
# exit it looks for NAME.ARG1_ARG2.KIND, then NAME.ARG1.KIND, then NAME.KIND.
# Without an out file it prints $FAKE_OUTPUT, without an exit file it exits
# with $FAKE_EXIT. When NAME.stdin exists, its standard input is saved in
# NAME.stdin.got. When NAME.linger exists, it leaves a child running for that
# many seconds that holds its output open, as wl-copy and a browser do.
FAKE = """#!/bin/sh
name=$(basename "$0")
dir=$(dirname "$0")
printf '%s' "$name" >> "$FAKE_LOG"
for arg in "$@"; do printf ' %s' "$arg" >> "$FAKE_LOG"; done
printf '\\n' >> "$FAKE_LOG"
pick() {
    for key in "$name.$1_$2" "$name.$1" "$name"; do
        if [ -f "$dir/$key.$3" ]; then echo "$dir/$key.$3"; return; fi
    done
}
if [ -f "$dir/$name.stdin" ]; then cat > "$dir/$name.stdin.got"; fi
if [ -f "$dir/$name.linger" ]; then sleep "$(cat "$dir/$name.linger")" & fi
file=$(pick "$1" "$2" out)
if [ -n "$file" ]; then cat "$file"; else printf '%s' "$FAKE_OUTPUT"; fi
file=$(pick "$1" "$2" sleep)
if [ -n "$file" ]; then sleep "$(cat "$file")"; fi
file=$(pick "$1" "$2" exit)
if [ -n "$file" ]; then exit "$(cat "$file")"; fi
exit "${FAKE_EXIT:-0}"
"""


def write_script(path, text):
    """Write TEXT to PATH as an executable script; return PATH."""
    path = pathlib.Path(path)
    path.write_text(text)
    path.chmod(0o755)
    return path


POISON_DIR = pathlib.Path(tempfile.mkdtemp(prefix="tailscale-applet-poison-"))
atexit.register(shutil.rmtree, POISON_DIR, True)
for _name in GUARDED:
    write_script(POISON_DIR / _name, POISON)
os.environ["PATH"] = f"{POISON_DIR}{os.pathsep}{os.environ.get('PATH', '')}"


def poison_calls():
    """The poison commands run so far, one line each."""
    log = POISON_DIR / "calls"
    return log.read_text().splitlines() if log.exists() else []


class CheckedTestCase(unittest.TestCase):
    """A test case that fails when one of its tests reached a poison command."""

    def setUp(self):
        """Remember how many real commands have already run."""
        self.poisoned_before = len(poison_calls())

    def tearDown(self):
        """Fail if a real command ran during the test."""
        self.assertEqual(poison_calls()[self.poisoned_before:], [], "a real command would have run")


def fixture(name):
    """The saved state in fixtures/NAME.json."""
    return json.loads((ROOT / "fixtures" / f"{name}.json").read_text())


def fenced_env(base, first=None, **extra):
    """This process's environment with HOME and the XDG folders inside BASE.

    FIRST, a folder, goes before the PATH (which starts with the poison
    folder); EXTRA adds or replaces variables.
    """
    base = pathlib.Path(base)
    path = os.environ["PATH"] if first is None else f"{first}{os.pathsep}{os.environ['PATH']}"
    env = {**os.environ, "PATH": path, "HOME": str(base / "home"),
           **{name: str(base / name.lower()) for name in XDG_NAMES}}
    for name in ("home",) + tuple(name.lower() for name in XDG_NAMES):
        (base / name).mkdir(exist_ok=True)
    env.update(extra)
    return env


def run_cli(*args, env):
    """Run the command line with ARGS in ENV; return the finished process."""
    return subprocess.run([sys.executable, "-I", str(CLI), *args], env=env, capture_output=True, text=True,
                          check=False)


class FakeTools:
    """Stand-in tailscale, wl-copy, xdg-open, pkexec and notify-send in a temporary folder, with a fenced environment.

    The folder goes first on PATH unless ON_PATH is false; then PATH holds
    nothing but an empty folder, as on a machine without the commands. Each
    stand-in prints OUTPUT and exits with EXIT_CODE unless set() says otherwise.
    """

    NAMES = GUARDED

    def __init__(self, output="", exit_code=0, on_path=True):
        """Make a temporary folder with a bin directory for the stand-in commands."""
        self.folder = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.folder.name)
        self.dir = self.base / "bin"
        self.dir.mkdir()
        for name in self.NAMES:
            write_script(self.dir / name, FAKE)
        self.log = self.base / "log"
        env = fenced_env(self.base, self.dir if on_path else None, FAKE_LOG=str(self.log), FAKE_OUTPUT=output,
                         FAKE_EXIT=str(exit_code))
        if not on_path:
            empty = self.base / "empty"
            empty.mkdir()
            env["PATH"] = str(empty)
        self.env = env

    def set(self, name, output=None, exit_code=None, sleep=None, sub=""):
        """Make the stand-in NAME print OUTPUT, exit with EXIT_CODE or wait SLEEP seconds first.

        SUB limits it to calls whose first argument is SUB ("switch") or
        whose first two are joined by "_" ("switch_--list").
        """
        key = f"{name}.{sub}" if sub else name
        for suffix, value in (("out", output), ("exit", exit_code), ("sleep", sleep)):
            if value is not None:
                (self.dir / f"{key}.{suffix}").write_text(str(value))

    def linger(self, name, seconds):
        """Make the stand-in NAME leave a child holding its output open for SECONDS after it exits."""
        (self.dir / f"{name}.linger").write_text(str(seconds))

    def keep_stdin(self, name):
        """Save what the stand-in NAME is given on its standard input; read it with stdin()."""
        (self.dir / f"{name}.stdin").write_text("")

    def stdin(self, name):
        """What the stand-in NAME was given on its standard input."""
        return (self.dir / f"{name}.stdin.got").read_text()

    def use(self, case):
        """Run the rest of the test CASE in this environment."""
        patcher = mock.patch.dict(os.environ, self.env)
        patcher.start()
        case.addCleanup(patcher.stop)
        case.addCleanup(self.close)
        return self

    def run_cli(self, *args):
        """Run the command line with ARGS against the stand-in commands; return the finished process."""
        return run_cli(*args, env=self.env)

    def calls(self):
        """The stand-in commands run so far, one line of arguments each."""
        text = self.log.read_text() if self.log.exists() else ""
        return text[:text.rfind("\n") + 1].splitlines()

    def close(self):
        """Remove the temporary folder."""
        self.folder.cleanup()
