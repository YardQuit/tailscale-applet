# actions.py: turn Tailscale on and off, log in, switch and rename connections, pick an exit node, copy text.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run what an applet's popup asks for. Each action returns the line to show
(possibly empty) or raises tailscale.CommandError with the reason.

Profile IDs, addresses and the user name are checked before they reach a
command line, so a value can never pass for an option.
"""

import html
import ipaddress
import os
import re
import subprocess
import tempfile
import threading
import time

from . import tailscale
from .model import display_host_name, account_label, elide
from .tailscale import CommandError

# Seconds `tailscale up` is given to print a login link.
LOGIN_WAIT = 15
LOGIN_URL = re.compile(r"https?://\S+")
PROFILE_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]*")
USER_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
ACCESS_DENIED = ("This account may not control Tailscale; choose “Allow this account to control Tailscale” "
                 "in the popup")


def cli(args):
    """Run `tailscale` with ARGS and return what it printed; raises CommandError with the reason when it fails."""
    result = tailscale.run(["tailscale", *args], tailscale.ACTION_TIMEOUT)
    if result.code != 0:
        text = tailscale.failure_text(result)
        raise CommandError(f"{ACCESS_DENIED}. {elide(text)}" if "access denied" in text.lower() else elide(text))
    return result.out


def read_json(args, what):
    """The parsed output of `tailscale` with ARGS; raises CommandError when it fails or is not JSON."""
    try:
        return tailscale.parse_json(cli(args), what)
    except ValueError as error:
        raise CommandError(str(error)) from None


def read_status():
    """Tailscale's status, parsed (without the peers)."""
    status = read_json(["status", "--json", "--peers=false"], "tailscale status")
    return status if isinstance(status, dict) else {}


def read_profiles():
    """The profiles of `tailscale switch --list --json`, as a list."""
    profiles = read_json(["switch", "--list", "--json"], "the connections")
    return [profile for profile in profiles if isinstance(profile, dict)] if isinstance(profiles, list) else []


def check_profile_id(profile_id):
    """PROFILE_ID when it can be a profile ID, else raises CommandError."""
    if not PROFILE_ID.fullmatch(profile_id):
        raise CommandError(f"Not a connection ID: {profile_id}")
    return profile_id


def up():
    """Turn Tailscale on."""
    cli(["up"])
    return "Tailscale is on"


def down():
    """Turn Tailscale off."""
    cli(["down"])
    return "Tailscale is off"


def toggle():
    """Turn Tailscale off when it runs or waits for approval, log in when it needs that, else turn it on."""
    try:
        state = read_status().get("BackendState")
    except CommandError:
        state = None
    if state in ("Running", "NeedsMachineAuth"):
        return down()
    return login() if state == "NeedsLogin" else up()


def open_url(url):
    """Open URL in the browser.

    xdg-open may run the browser itself and stay until it closes, so it is not
    waited for past the first seconds (see tailscale.launch).
    """
    result = tailscale.launch(["xdg-open", url])
    if result.code != 0:
        raise CommandError(elide(tailscale.failure_text(result, "xdg-open")))
    return "Opened the login page in your browser"


def link_from_up():
    """Start `tailscale up` and wait up to LOGIN_WAIT seconds for a login link in its output.

    Returns (link, ""), or (None, output) when `tailscale up` finished without
    one; raises CommandError when it fails or the wait ends. A running
    `tailscale up` is left to go on once the link is found (the daemon keeps
    the login going); it is stopped when no link came.
    """
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "up")
        with open(path, "wb") as sink:
            try:
                process = subprocess.Popen(["tailscale", "up"], stdin=subprocess.DEVNULL, stdout=sink,
                                           stderr=subprocess.STDOUT, start_new_session=True)
            except FileNotFoundError:
                raise CommandError(tailscale.not_installed("tailscale")) from None
        deadline = time.monotonic() + LOGIN_WAIT
        while True:
            code = process.poll()
            with open(path, encoding="utf-8", errors="replace") as source:
                text = source.read()
            match = LOGIN_URL.search(text)
            if match:
                threading.Thread(target=process.wait, daemon=True).start()
                return match.group(0), ""
            if code is not None:
                if code != 0:
                    raise CommandError(elide(text) or f"tailscale exited with code {code}")
                return None, text
            if time.monotonic() >= deadline:
                process.terminate()
                process.wait()
                raise CommandError("Tailscale login link not available yet")
            time.sleep(0.1)


def login():
    """Open the login page: the link Tailscale already waits with, else the one `tailscale up` prints."""
    try:
        link = str(read_status().get("AuthURL") or "").strip()
    except CommandError:
        link = ""
    if not LOGIN_URL.fullmatch(link):
        link, _ = link_from_up()
        if link is None:
            return "Tailscale is on"
    return open_url(link)


def switch(profile_id):
    """Switch to the connection PROFILE_ID."""
    check_profile_id(profile_id)
    try:
        label = next((account_label(p) for p in read_profiles() if p.get("id") == profile_id), profile_id)
    except CommandError:
        label = profile_id
    cli(["switch", profile_id])
    return elide(f"Switched to {label}")


def rename(profile_id, name):
    """Give the connection PROFILE_ID the nickname NAME.

    `tailscale set --nickname` only reaches the selected connection, so
    another one is switched to, renamed and the selected one switched back
    to, whatever happens. The first failure is the one reported.
    """
    name = name.strip()
    if not name:
        raise CommandError("The name is empty")
    check_profile_id(profile_id)
    profiles = read_profiles()
    selected = next((str(p.get("id")) for p in profiles if p.get("selected") is True), "")
    if not selected or profile_id not in (str(p.get("id")) for p in profiles):
        raise CommandError("No such connection")
    if profile_id == selected:
        cli(["set", f"--nickname={name}"])
        return elide(f"Renamed to {name}")
    failure = None
    try:
        cli(["switch", profile_id])
        cli(["set", f"--nickname={name}"])
    except CommandError as error:
        failure = error
    try:
        cli(["switch", selected])
    except CommandError as error:
        failure = failure or error
    if failure:
        raise failure
    return elide(f"Renamed to {name}")


def exit_node(target):
    """Use the exit node at the IPv4 address TARGET, or none when TARGET is "--none"."""
    if target == "--none":
        cli(["set", "--exit-node="])
        return "Exit node off"
    try:
        address = str(ipaddress.IPv4Address(target))
    except ValueError:
        raise CommandError(f"Not an IPv4 address: {target}") from None
    title = address
    try:
        peers = read_json(["status", "--json"], "tailscale status").get("Peer") or {}
        title = next((display_host_name(p.get("HostName"), p.get("DNSName")) for p in peers.values()
                      if address in (p.get("TailscaleIPs") or ())), address)
    except (CommandError, AttributeError):
        pass
    cli(["set", f"--exit-node={address}"])
    return elide(f"Using exit node {title}")


def allow_operator():
    """Make this account Tailscale's operator, after asking for an administrator password."""
    user = tailscale.current_user()
    if not USER_NAME.fullmatch(user):
        raise CommandError(f"Not a usable account name: {user}")
    result = tailscale.run(["pkexec", "tailscale", "set", f"--operator={user}"])
    if result.code != 0:
        raise CommandError(elide(tailscale.failure_text(result, "pkexec")))
    return "This account can now control Tailscale"


def copy(text):
    """Put TEXT on the clipboard."""
    result = tailscale.run(["wl-copy"], tailscale.ACTION_TIMEOUT, stdin=text, leaves_child=True)
    if result.code != 0:
        raise CommandError(elide(tailscale.failure_text(result, "wl-copy")))
    return elide(f"Copied {text}")


def notify(message):
    """Show MESSAGE as a desktop notification; a notification that cannot be shown is ignored.

    Notification services read the body as simple markup, so &, < and > are
    escaped to show as written.
    """
    try:
        tailscale.run(["notify-send", "--app-name=tailscale-applet", "--", "Tailscale",
                       html.escape(message, quote=False)],
                      tailscale.ACTION_TIMEOUT)
    except CommandError:
        pass
