# view.py: turn the saved state of Tailscale into the view an applet draws.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure rules of the applet: the saved state (see tailscale.py) in, one
JSON-ready dictionary out. Every text, row and action's arguments an applet
shows is decided here; the field list is in the interface document.
"""

from .model import (account_label, clean_dns_name, display_host_name, elide, filter_ipv4, filter_ipv6,
                    is_mullvad_peer, os_kind, printable)

# The most machines shown without a search field.
SEARCH_FROM = 9
PHRASES = ("Encrypting connections", "Sending secrets", "Guarding wires", "Braiding packets", "Polishing tunnels",
           "Hiding routes", "Sealing ports", "Sorting tailnets", "Shuffling keys", "Watching machines")
TEXTS = {"machines": "MACHINES", "exitNodes": "EXIT NODES", "connections": "CONNECTIONS",
         "search": "Search machines ( / )", "noMatch": "No machines match.", "copyHint": "Copy to clipboard",
         "renameHint": "Rename connection", "phrases": list(PHRASES), "busy": "Working…"}
# kind: (kindText, subtitle); a subtitle of None is the error text.
KINDS = {
    "connected": ("Connected", ""),
    "disconnected": ("Disconnected", "Tailscale is disconnected"),
    "login": ("Needs login", "Log in to connect this device"),
    "approval": ("Waiting for approval", "An admin of the tailnet has to approve this device"),
    "starting": ("Starting", "Tailscale is starting"),
    "unavailable": ("Tailscale is not running", "Start the tailscaled service"),
    "missing": ("Tailscale is not installed", "Tailscale CLI is not installed or not on PATH."),
    "unknown": ("Could not read Tailscale's state", None),
}
BACKEND_KINDS = {"Running": "connected", "Stopped": "disconnected", "NeedsLogin": "login",
                 "NeedsMachineAuth": "approval"}
OPERATOR_TEXT = "Allow this account to control Tailscale"
OPERATOR_HINT = ("Asks for an administrator password once; then this account can turn Tailscale on and off "
                 "and change its settings.")


def kind_of(state):
    """The kind of a saved state: connected, disconnected, login, approval, starting, unavailable or missing."""
    if state.get("missing"):
        return "missing"
    status = state.get("status")
    if not isinstance(status, dict):
        return "unavailable"
    return BACKEND_KINDS.get(status.get("BackendState"), "starting")


def base_view(kind, error="", light=False):
    """A view of KIND with every field at its quiet value."""
    kind_text, subtitle = KINDS[kind]
    toggle_hints = {"connected": "Turn Tailscale off", "approval": "Turn Tailscale off",
                    "login": "Log in to Tailscale"}
    toggle_shown = kind not in ("missing", "unknown")
    return {
        "ok": kind != "unknown", "kind": kind, "kindText": kind_text, "title": "Tailscale",
        "subtitle": error if subtitle is None else subtitle, "error": error,
        "badge": "login" if kind in ("login", "approval") else "",
        "crossed": kind not in ("connected", "login", "approval"), "dimmed": kind != "connected",
        "toggle": {"shown": toggle_shown, "checked": kind in ("connected", "approval"),
                   "hint": toggle_hints.get(kind, "Turn Tailscale on"), "args": ["toggle"] if toggle_shown else None},
        "offer": "", "offerText": "", "offerHint": "", "offerArgs": [],
        "light": light, "machinesShown": kind == "connected", "machines": [], "machinesTitle": TEXTS["machines"],
        "machinesFilteredTitle": "MACHINES · %1 OF %2",
        "machinesEmpty": "Loading machines…" if light else "", "searchShown": False,
        "exitNodesShown": False, "exitNodes": [], "accounts": [], "accountsShown": False, "texts": TEXTS,
    }


def unknown_view(error):
    """The view for a state that could not be read at all, with ERROR as its reason."""
    return base_view("unknown", elide(error))


def peers_of(status):
    """The (node ID, peer) pairs of a status, in the order given."""
    peers = status.get("Peer") or {}
    return [(str(peer.get("ID") or key), peer) for key, peer in peers.items()]


def copy_args(value):
    """The arguments that copy VALUE, or None when there is no value."""
    return ["copy", "--", value] if value else None


def machine_row(node_id, node, is_self):
    """The row of one machine; NODE is its entry of `tailscale status --json`."""
    title = display_host_name(node.get("HostName"), node.get("DNSName"))
    dns = printable(clean_dns_name(node.get("DNSName")))
    ipv4 = (filter_ipv4(node.get("TailscaleIPs")) or [""])[0]
    ipv6 = (filter_ipv6(node.get("TailscaleIPs")) or [""])[0]
    caption = " · ".join(part for part in ("this device" if is_self else "", ipv4, dns) if part)
    values = [value for value in (title, dns, ipv6, ipv4) if value]
    return {"key": node_id, "self": is_self, "title": title, "os": os_kind(node.get("OS")), "caption": caption,
            "search": " ".join(part for part in (title, dns, ipv4) if part).lower(),
            "copy": [{"label": value, "args": ["copy", "--", value]} for value in values],
            "copyIpv4": copy_args(ipv4), "copyName": copy_args(title), "copyDns": copy_args(dns)}


def machines_of(status):
    """The machine rows: this device first, then the online peers (not Mullvad nodes) by name."""
    rows = [machine_row(str(status["Self"].get("ID") or "self"), status["Self"], True)] if status.get("Self") else []
    peers = [machine_row(node_id, peer, False) for node_id, peer in peers_of(status)
             if peer.get("Online") is True and not is_mullvad_peer(peer)]
    return rows + sorted(peers, key=lambda row: row["title"].casefold())


def exit_nodes_of(status):
    """The exit-node rows: online peers offering one (not Mullvad nodes) and the one in use, by name.

    The one in use is always listed, Mullvad node or not, so it can be turned off.
    """
    rows = []
    for node_id, peer in peers_of(status):
        in_use = peer.get("ExitNode") is True
        addresses = filter_ipv4(peer.get("TailscaleIPs"))
        offered = peer.get("ExitNodeOption") is True and peer.get("Online") is True
        if not in_use and (not offered or is_mullvad_peer(peer) or not addresses):
            continue
        rows.append({"key": node_id, "title": display_host_name(peer.get("HostName"), peer.get("DNSName")),
                     "active": in_use, "hint": "Disconnect" if in_use else "Connect",
                     "args": ["exit-node", "--none"] if in_use else ["exit-node", addresses[0]]})
    return sorted(rows, key=lambda row: row["title"].casefold())


def accounts_of(accounts):
    """The connection rows, in the order Tailscale lists them."""
    return [{"key": str(account.get("id") or ""), "title": account_label(account),
             "selected": account.get("selected") is True,
             "hint": "In use" if account.get("selected") is True else "Switch to this connection",
             "args": None if account.get("selected") is True else ["switch", str(account.get("id") or "")],
             "renameArgs": ["rename", str(account.get("id") or ""), "--"]} for account in accounts or ()]


def operator_offered(state):
    """True when this account is neither Tailscale's operator nor root and so cannot control it."""
    if state.get("user") == "root":
        return False
    prefs = state.get("prefs")
    refused = "profiles access denied" in str(state.get("accountsError") or "").lower()
    return refused or (isinstance(prefs, dict) and prefs.get("OperatorUser") != state.get("user"))


def build_view(state, light=False):
    """The view of the saved STATE; LIGHT leaves out machines, exit nodes, connections and the operator check."""
    kind = kind_of(state)
    status = state.get("status") if isinstance(state.get("status"), dict) else {}
    view = base_view(kind, elide(state.get("statusError")) if kind == "unavailable" else "", light)
    if status.get("Self"):
        view["title"] = display_host_name(status["Self"].get("HostName"), status["Self"].get("DNSName"))
    if light or kind in ("missing", "unavailable"):
        return view
    if operator_offered(state):
        view.update(offer="operator", offerText=OPERATOR_TEXT, offerHint=OPERATOR_HINT, offerArgs=["allow-operator"])
    if state.get("accountsError") and "access denied" not in state["accountsError"].lower():
        view["error"] = elide("Could not list Tailscale connections: " + state["accountsError"])
    view["accounts"] = accounts_of(state.get("accounts"))
    view["accountsShown"] = len(view["accounts"]) > 1
    if kind != "connected":
        return view
    view["machines"] = machines_of(status)
    count = len(view["machines"])
    view["machinesTitle"] = f"MACHINES · {count}" if count else TEXTS["machines"]
    view["machinesEmpty"] = "" if count > 1 else "No machines found on this tailnet."
    view["searchShown"] = count >= SEARCH_FROM
    view["exitNodes"] = exit_nodes_of(status)
    view["exitNodesShown"] = bool(view["exitNodes"])
    return view
