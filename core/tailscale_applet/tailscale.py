# tailscale.py: run tailscale and its helper commands, read its state, load saved states.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Everything that touches the outside: running `tailscale`, `wl-copy`,
`xdg-open`, `pkexec` and `notify-send`, collecting the saved state the view
is built from, and reading a saved state from a file.

Commands run without a shell, with their arguments as a list.

The saved state is one dictionary:
    status         `tailscale status --json`, parsed, or None
    statusError    what the command said when it failed
    accounts       `tailscale switch --list --json`, parsed, or None
    accountsError  what the command said when it failed
    prefs          `tailscale debug prefs`, parsed, or None
    user           the account the core runs as
    missing        True when there is no `tailscale` command
"""

import collections
import json
import os
import pwd
import shutil
import subprocess
import tempfile
import threading

# Seconds each command of the status command may take.
STATUS_TIMEOUT = 10
# Seconds each `tailscale` call of an action may take.
ACTION_TIMEOUT = 30
# Seconds a launched command (see launch) is given to fail before it counts as started.
LAUNCH_WAIT = 3

Result = collections.namedtuple("Result", "code out err")


class CommandError(Exception):
    """A command could not be run or did not finish; the message says why, for the panel."""


def not_installed(name):
    """The text for a missing command NAME."""
    if name == "tailscale":
        return "Tailscale CLI is not installed or not on PATH."
    return f"{name} is not installed or not on PATH."


def run(argv, timeout=None, stdin=None, leaves_child=False):
    """Run the command ARGV (a list), giving it STDIN as text; return a Result of exit code, output and errors.

    TIMEOUT is in seconds; None waits for ever. LEAVES_CHILD is for commands
    that leave a process running after they exit (wl-copy keeps the clipboard,
    xdg-open starts a browser): their output goes to a file, not a pipe the
    child would hold open, and comes back as the errors, with the output empty.
    Raises CommandError when the command is not installed, cannot start or
    does not finish in time.
    """
    try:
        if not leaves_child:
            done = subprocess.run(argv, input=stdin, capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=timeout, check=False)
            return Result(done.returncode, done.stdout, done.stderr)
        with tempfile.TemporaryFile() as sink:
            done = subprocess.run(argv, input=None if stdin is None else stdin.encode(), stdout=sink,
                                  stderr=subprocess.STDOUT, timeout=timeout, check=False, start_new_session=True)
            sink.seek(0)
            return Result(done.returncode, "", sink.read().decode("utf-8", "replace"))
    except FileNotFoundError:
        raise CommandError(not_installed(argv[0])) from None
    except subprocess.TimeoutExpired:
        raise CommandError(f"{argv[0]} did not finish within {timeout:g} s") from None
    except OSError as error:
        raise CommandError(f"Could not run {argv[0]}: {error.strerror or error}") from None


def launch(argv, wait=None):
    """Start the command ARGV (a list) in its own session and return a Result once it is under way.

    For commands that may stay running for as long as what they start (xdg-open
    can run the browser itself). When ARGV exits within WAIT seconds (default
    LAUNCH_WAIT) the Result
    holds its exit code and output, as for run with LEAVES_CHILD; when it is
    still running then, it is left to go on and the Result has code 0. Raises
    CommandError when the command is not installed or cannot start.
    """
    with tempfile.TemporaryFile() as sink:
        try:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
                                       start_new_session=True)
        except FileNotFoundError:
            raise CommandError(not_installed(argv[0])) from None
        except OSError as error:
            raise CommandError(f"Could not run {argv[0]}: {error.strerror or error}") from None
        try:
            code = process.wait(LAUNCH_WAIT if wait is None else wait)
        except subprocess.TimeoutExpired:
            threading.Thread(target=process.wait, daemon=True).start()
            return Result(0, "", "")
        sink.seek(0)
        return Result(code, "", sink.read().decode("utf-8", "replace"))


def current_user():
    """The name of the account the core runs as, from the password database."""
    return pwd.getpwuid(os.getuid()).pw_name


def failure_text(result, name="tailscale"):
    """What a failed Result of the command NAME said: its errors, else its output, else its exit code."""
    return result.err.strip() or result.out.strip() or f"{name} exited with code {result.code}"


def parse_json(text, what):
    """TEXT parsed as JSON; raises ValueError naming WHAT when it is not."""
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError(f"Could not read {what}") from None


def empty_state(user=None):
    """A saved state with nothing read yet."""
    return {"status": None, "statusError": "", "accounts": None, "accountsError": "", "prefs": None,
            "user": current_user() if user is None else user, "missing": False}


def collect(light=False):
    """Read Tailscale's state; LIGHT reads only the status, without the peers.

    A failed `tailscale status` is kept in the state (the daemon is down); a
    status that cannot be parsed raises ValueError. A failure of the
    connections list or of the preferences is kept or ignored, never fatal.
    """
    state = empty_state()
    if shutil.which("tailscale") is None:
        state["missing"] = True
        return state
    args = ["tailscale", "status", "--json"] + (["--peers=false"] if light else [])
    try:
        result = run(args, STATUS_TIMEOUT)
    except CommandError as error:
        state["statusError"] = str(error)
        return state
    if result.code != 0:
        state["statusError"] = failure_text(result)
        return state
    state["status"] = parse_json(result.out, "tailscale status")
    if light:
        return state
    try:
        result = run(["tailscale", "switch", "--list", "--json"], STATUS_TIMEOUT)
        if result.code == 0:
            state["accounts"] = parse_json(result.out, "the connections")
        else:
            state["accountsError"] = failure_text(result)
    except (CommandError, ValueError) as error:
        state["accountsError"] = str(error)
    try:
        result = run(["tailscale", "debug", "prefs"], STATUS_TIMEOUT)
        if result.code == 0:
            state["prefs"] = parse_json(result.out, "the preferences")
    except (CommandError, ValueError):
        pass
    return state


def load_fixture(path):
    """The saved state in the file PATH; raises OSError or ValueError when it cannot be read."""
    with open(path, encoding="utf-8") as handle:
        data = parse_json(handle.read(), "the saved state")
    if not isinstance(data, dict):
        raise ValueError("Could not read the saved state")
    return {**empty_state("user"), **data}
