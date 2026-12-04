# model.py: names, addresses and labels taken from Tailscale's output.
# SPDX-License-Identifier: GPL-3.0-or-later AND MIT
"""Small pure helpers that turn what `tailscale` prints into names and labels.

Adapted from Omarchy's Tailscale widget (basecamp/omarchy), copyright David
Heinemeier Hansson, under the MIT licence in LICENSES/MIT.txt.
"""

import re
import unicodedata

# Longest text taken from a command before it is cut, in characters.
ELIDE_LIMIT = 140
MULLVAD_SUFFIX = ".mullvad.ts.net"
# Characters that change the direction text is shown in.
BIDI_CONTROLS = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def elide(text, limit=ELIDE_LIMIT):
    """TEXT with runs of whitespace made single spaces, cut to LIMIT characters with "…" when longer."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 3] + "…"


def clean_dns_name(name):
    """The DNS name NAME without its trailing dot."""
    name = str(name or "")
    return name[:-1] if name.endswith(".") else name


def short_dns_name(name):
    """The first label of the DNS name NAME, or "" when it is empty."""
    name = printable(clean_dns_name(name))
    return name.split(".")[0] if name else ""


def printable(text):
    """TEXT without control characters, line and paragraph separators and bidi controls.

    A peer chooses its own host name; this keeps such a name from breaking a
    line, reordering what is shown or running as a command when pasted into a
    terminal. Other format characters stay, such as the joiners emoji and
    some scripts need.
    """
    return "".join(char for char in str(text or "")
                   if unicodedata.category(char) not in ("Cc", "Zl", "Zp") and char not in BIDI_CONTROLS)


def display_host_name(host_name, dns_name):
    """The name to show for a machine: its host name, else the first DNS label, else "Unknown".

    An empty host name and "localhost" count as no name. Control and format
    characters are removed (see printable).
    """
    host = printable(host_name).strip()
    if host and host.lower() != "localhost":
        return host
    return short_dns_name(dns_name) or host or "Unknown"


def filter_ipv4(addresses):
    """The Tailscale IPv4 addresses (100.x) among ADDRESSES, in order."""
    return [str(ip) for ip in addresses or () if str(ip or "").startswith("100.")]


def filter_ipv6(addresses):
    """The Tailscale IPv6 addresses (fd7a:115c:a1e0::/48) among ADDRESSES, in order."""
    return [str(ip) for ip in addresses or () if str(ip or "").lower().startswith("fd7a:115c:a1e0:")]


def is_mullvad_host(name):
    """True when NAME is a host name under mullvad.ts.net."""
    name = str(name or "").lower()
    return len(name) > len(MULLVAD_SUFFIX) and name.endswith(MULLVAD_SUFFIX)


def is_mullvad_peer(peer):
    """True when PEER, an entry of `tailscale status --json`, is a Mullvad exit node."""
    return is_mullvad_host(clean_dns_name(peer.get("DNSName"))) or is_mullvad_host(peer.get("HostName"))


def os_kind(os_name):
    """The icon family of an operating system name: linux, apple, windows, android or other."""
    name = str(os_name or "").lower()
    if name in ("macos", "ios"):
        return "apple"
    return name if name in ("linux", "windows", "android") else "other"


def account_label(account):
    """The name to show for a profile of `tailscale switch --list --json`.

    A nickname that only repeats the login name says nothing, so the tailnet
    name is preferred then, which keeps several profiles of one login apart.
    """
    if not account:
        return "Unknown account"
    nickname = str(account.get("nickname") or "")
    login = str(account.get("account") or "")
    if nickname and nickname != login:
        return nickname
    return str(account.get("tailnet") or login or account.get("id") or "Unknown account")
