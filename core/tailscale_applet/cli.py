# cli.py: the tailscale-applet command line, which every desktop's applet calls.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line of the shared core.

    tailscale-applet status [--light] [--preview NAME] [--fixture FILE]
        Print the view (see view.py) as one JSON object and exit 0, also when
        Tailscale is missing, not running or its output cannot be read ("ok"
        is false then, for the last). --light reads only the status, without
        the peers, for the bar's slow poll. --preview shows the saved state
        fixtures/NAME.json (NAME of letters, digits, "-" and "_"); for tests,
        --fixture shows a saved state from any file.

    tailscale-applet [--notify] toggle|up|down|login
    tailscale-applet [--notify] switch ID
    tailscale-applet [--notify] rename ID NAME
    tailscale-applet [--notify] exit-node IPV4|--none
    tailscale-applet [--notify] allow-operator
    tailscale-applet [--notify] copy TEXT
        Run an action. It prints one line when it worked and exits 0, or prints
        the reason on standard error and exits 1. --notify also sends a
        failure as a desktop notification.
"""

import argparse
import json
import pathlib
import re
import sys

from . import __version__, actions, tailscale, view
from .tailscale import CommandError

FIXTURES = pathlib.Path(__file__).resolve().parent.parent.parent / "fixtures"
PREVIEW_NAME = re.compile(r"[A-Za-z0-9_-]+")


def preview_path(name):
    """The saved state fixtures/NAME.json; raises ValueError for a bad or unknown NAME."""
    path = FIXTURES / f"{name}.json"
    if not PREVIEW_NAME.fullmatch(name) or not path.is_file():
        raise ValueError(f"No saved state named {name}")
    return path


def status_command(args):
    """Print the view of Tailscale's state, or of a saved state; always exits 0."""
    try:
        if args.preview is not None:
            state = tailscale.load_fixture(preview_path(args.preview))
        elif args.fixture:
            state = tailscale.load_fixture(args.fixture)
        else:
            state = tailscale.collect(args.light)
        result = view.build_view(state, args.light)
    except (OSError, ValueError, CommandError, AttributeError, TypeError, KeyError) as error:
        result = view.unknown_view(str(error) or "Could not read Tailscale's state")
    print(json.dumps(result))
    return 0


def parser():
    """The argument parser for every subcommand."""
    top = argparse.ArgumentParser(prog="tailscale-applet",
                                  description="Tailscale state and actions for desktop applets.")
    top.add_argument("--version", action="version", version=f"tailscale-applet {__version__}")
    top.add_argument("--notify", action="store_true", help="also send a failure as a desktop notification")
    commands = top.add_subparsers(dest="command", required=True)

    status = commands.add_parser("status", help="print the state as JSON")
    status.add_argument("--light", action="store_true", help="read only the status, without the peers")
    status.add_argument("--preview", metavar="NAME", help="show the saved state fixtures/NAME.json")
    status.add_argument("--fixture", help="show this saved state instead of Tailscale's")

    for name, text in (("toggle", "turn Tailscale off or on, or log in"), ("up", "turn Tailscale on"),
                       ("down", "turn Tailscale off"), ("login", "open the login page"),
                       ("allow-operator", "let this account control Tailscale")):
        commands.add_parser(name, help=text)
    commands.add_parser("switch", help="switch to a connection").add_argument("id")
    rename = commands.add_parser("rename", help="rename a connection")
    rename.add_argument("id")
    rename.add_argument("name")
    exit_node = commands.add_parser("exit-node", help="use an exit node, or none with --none")
    exit_node.add_argument("target", nargs="?", metavar="IPV4", help="the exit node's IPv4 address")
    exit_node.add_argument("--none", action="store_true", help="use no exit node")
    commands.add_parser("copy", help="copy text to the clipboard").add_argument("text")
    return top


def run_action(args):
    """Run the action command in ARGS; return the line to print."""
    if args.command == "switch":
        return actions.switch(args.id)
    if args.command == "rename":
        return actions.rename(args.id, args.name)
    if args.command == "exit-node":
        if bool(args.target) == args.none:
            raise CommandError("Give an exit node's IPv4 address, or --none")
        return actions.exit_node("--none" if args.none else args.target)
    if args.command == "copy":
        return actions.copy(args.text)
    return {"toggle": actions.toggle, "up": actions.up, "down": actions.down, "login": actions.login,
            "allow-operator": actions.allow_operator}[args.command]()


def main(argv=None):
    """Run the command line; return the exit status."""
    argv = sys.argv[1:] if argv is None else list(argv)
    args = parser().parse_args(argv)
    if args.command == "status":
        return status_command(args)
    try:
        line = run_action(args)
    except CommandError as error:
        print(error, file=sys.stderr)
        if args.notify:
            actions.notify(str(error))
        return 1
    if line:
        print(line)
    return 0
