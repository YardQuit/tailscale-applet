# test_view.py: tests of the view built from saved states.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every kind and field of the view, for each saved state in fixtures/."""

import copy
import unittest

import support
from tailscale_applet import model, view


def build(name, light=False):
    """The view of the saved state fixtures/NAME.json."""
    return view.build_view(support.fixture(name), light)


def titles(rows):
    """The titles of ROWS."""
    return [row["title"] for row in rows]


class KindTest(unittest.TestCase):
    """The kind, its texts and the bar icon's flags in each situation."""

    CASES = {
        "connected": ("connected", "Connected", "", "", False, False, "Turn Tailscale off", True),
        "connected-many": ("connected", "Connected", "", "", False, False, "Turn Tailscale off", True),
        "stopped": ("disconnected", "Disconnected", "Tailscale is disconnected", "", True, True,
                    "Turn Tailscale on", False),
        "needs-login": ("login", "Needs login", "Log in to connect this device", "login", False, True,
                        "Log in to Tailscale", False),
        "starting": ("starting", "Starting", "Tailscale is starting", "", True, True, "Turn Tailscale on", False),
        "daemon-down": ("unavailable", "Tailscale is not running", "Start the tailscaled service", "", True, True,
                        "Turn Tailscale on", False),
    }

    def test_each_fixture(self):
        """Each fixture gives its expected kind, texts, badge and hint."""
        for name, (kind, text, subtitle, badge, crossed, dimmed, hint, checked) in self.CASES.items():
            with self.subTest(name):
                result = build(name)
                self.assertTrue(result["ok"])
                self.assertEqual((result["kind"], result["kindText"], result["subtitle"], result["badge"]),
                                 (kind, text, subtitle, badge))
                self.assertEqual((result["crossed"], result["dimmed"]), (crossed, dimmed))
                self.assertEqual(result["toggle"], {"shown": True, "checked": checked, "hint": hint,
                                                    "args": ["toggle"]})
                self.assertFalse(result["light"])

    def test_missing(self):
        """A missing tailscale command gives the missing view."""
        result = view.build_view({**support.fixture("daemon-down"), "missing": True, "statusError": ""})
        self.assertEqual((result["kind"], result["kindText"]), ("missing", "Tailscale is not installed"))
        self.assertEqual(result["subtitle"], "Tailscale CLI is not installed or not on PATH.")
        self.assertFalse(result["toggle"]["shown"])
        self.assertEqual((result["crossed"], result["dimmed"], result["error"]), (True, True, ""))

    def test_a_hidden_switch_runs_nothing(self):
        """When the switch is hidden, its arguments are null, so no key can run it."""
        result = view.build_view({**support.fixture("daemon-down"), "missing": True})
        self.assertEqual((result["toggle"]["shown"], result["toggle"]["args"]), (False, None))
        self.assertIsNone(view.unknown_view("x")["toggle"]["args"])

    def test_needs_machine_auth_is_approval(self):
        """A device waiting for an admin's approval says so, and its switch turns Tailscale off."""
        state = support.fixture("needs-login")
        state["status"]["BackendState"] = "NeedsMachineAuth"
        result = view.build_view(state)
        self.assertEqual((result["kind"], result["kindText"], result["badge"]), ("approval", "Waiting for approval",
                                                                                 "login"))
        self.assertEqual(result["subtitle"], "An admin of the tailnet has to approve this device")
        self.assertEqual(result["toggle"], {"shown": True, "checked": True, "hint": "Turn Tailscale off",
                                            "args": ["toggle"]})

    def test_other_backend_states_are_starting(self):
        """Other backend states count as starting."""
        for backend in ("NoState", "InUseOtherUser", ""):
            state = support.fixture("starting")
            state["status"]["BackendState"] = backend
            self.assertEqual(view.build_view(state)["kind"], "starting", backend)

    def test_unknown_view(self):
        """The unknown view carries the reason and is not ok."""
        result = view.unknown_view("No saved state named x")
        self.assertFalse(result["ok"])
        self.assertEqual((result["kind"], result["kindText"]), ("unknown", "Could not read Tailscale's state"))
        self.assertEqual((result["error"], result["subtitle"]), ("No saved state named x",) * 2)
        self.assertFalse(result["toggle"]["shown"])

    def test_daemon_down_shows_the_error_elided(self):
        """A daemon down view shows the error on one line, cut short."""
        state = support.fixture("daemon-down")
        state["statusError"] = "failed\n   to   connect " + "x" * 200
        error = view.build_view(state)["error"]
        self.assertTrue(error.startswith("failed to connect xxx"))
        self.assertEqual(len(error), 138)
        self.assertTrue(error.endswith("…"))

    def test_title(self):
        """The title is the host name for a device and the app name otherwise."""
        self.assertEqual(build("connected")["title"], "laptop")
        self.assertEqual(build("stopped")["title"], "laptop")
        for name in ("needs-login", "starting", "daemon-down"):
            self.assertEqual(build(name)["title"], "Tailscale", name)

    def test_texts(self):
        """The fixed texts are the same in every view."""
        texts = build("connected")["texts"]
        self.assertEqual(texts["exitNodes"], "EXIT NODES")
        self.assertEqual(texts["connections"], "CONNECTIONS")
        self.assertEqual(texts["search"], "Search machines ( / )")
        self.assertEqual(texts["noMatch"], "No machines match.")
        self.assertEqual(texts["copyHint"], "Copy to clipboard")
        self.assertEqual(texts["renameHint"], "Rename connection")
        self.assertEqual(texts["busy"], "Working…")
        self.assertEqual(len(texts["phrases"]), 10)
        self.assertEqual(texts["phrases"][0], "Encrypting connections")


class LightTest(unittest.TestCase):
    """A light view has no machines, exit nodes, connections or operator check."""

    def test_light_view(self):
        """The light view leaves out the lists."""
        result = build("connected", light=True)
        self.assertTrue(result["light"])
        self.assertEqual(result["kind"], "connected")
        self.assertEqual(result["title"], "laptop")
        self.assertEqual((result["machines"], result["exitNodes"], result["accounts"]), ([], [], []))
        self.assertEqual(result["machinesEmpty"], "Loading machines…")
        self.assertFalse(result["searchShown"])
        self.assertEqual(result["offer"], "")

    def test_light_view_leaves_out_the_operator_offer(self):
        """The light view has no offer to allow this account."""
        self.assertEqual(build("not-operator", light=True)["offer"], "")

    def test_light_view_keeps_the_kind_in_every_state(self):
        """The light view has the same kind as the full view."""
        for name in ("stopped", "needs-login", "starting", "daemon-down"):
            self.assertEqual(build(name, light=True)["kind"], build(name)["kind"], name)


class MachinesTest(unittest.TestCase):
    """The machine rows of a connected view."""

    def test_self_first_then_online_peers_by_name(self):
        """This device comes first, then online peers sorted by name."""
        rows = build("connected")["machines"]
        self.assertEqual(titles(rows), ["laptop", "Desktop", "gateway", "kiosk", "nas", "phone", "winbox"])
        self.assertEqual([row["self"] for row in rows], [True] + [False] * 6)

    def test_offline_and_mullvad_are_left_out(self):
        """Offline peers and Mullvad nodes are not listed."""
        text = " ".join(titles(build("connected")["machines"]))
        self.assertNotIn("oldserver", text)
        self.assertNotIn("mullvad", text)

    def test_self_row(self):
        """The row for this device has its key, caption and copy actions."""
        row = build("connected")["machines"][0]
        self.assertEqual(row["key"], "n1")
        self.assertEqual(row["caption"], "this device · 100.64.0.1 · laptop.example.ts.net")
        self.assertEqual(row["search"], "laptop laptop.example.ts.net 100.64.0.1")
        self.assertEqual(row["os"], "linux")

    def test_peer_row_and_copy_actions(self):
        """A peer row has its key, caption and copy actions."""
        row = build("connected")["machines"][1]
        self.assertEqual((row["key"], row["self"], row["title"], row["os"]), ("n2", False, "Desktop", "apple"))
        self.assertEqual(row["caption"], "100.64.0.2 · desktop.example.ts.net")
        self.assertEqual(row["search"], "desktop desktop.example.ts.net 100.64.0.2")
        self.assertEqual([item["label"] for item in row["copy"]],
                         ["Desktop", "desktop.example.ts.net", "fd7a:115c:a1e0::2", "100.64.0.2"])
        for item in row["copy"]:
            self.assertEqual(item["args"], ["copy", "--", item["label"]])
        self.assertEqual(row["copyIpv4"], ["copy", "--", "100.64.0.2"])
        self.assertEqual(row["copyName"], ["copy", "--", "Desktop"])
        self.assertEqual(row["copyDns"], ["copy", "--", "desktop.example.ts.net"])

    def test_operating_systems(self):
        """Each machine row has the icon name of its operating system."""
        by_title = {row["title"]: row["os"] for row in build("connected")["machines"]}
        self.assertEqual((by_title["laptop"], by_title["Desktop"], by_title["winbox"], by_title["phone"]),
                         ("linux", "apple", "windows", "android"))
        self.assertEqual(model.os_kind("iOS"), "apple")
        self.assertEqual(model.os_kind("freebsd"), "other")
        self.assertEqual(model.os_kind(""), "other")

    def test_localhost_takes_the_first_dns_label(self):
        """A name of localhost is replaced by the first label of the DNS name."""
        self.assertIn("kiosk", titles(build("connected")["machines"]))

    def test_control_characters_are_removed_from_host_names(self):
        """A peer's own host name loses newlines, other control characters and bidi controls."""
        state = support.fixture("connected")
        peer = next(p for p in state["status"]["Peer"].values() if p["HostName"] == "nas")
        peer["HostName"] = "na\u202es\nrm -rf ~\x1b[2J\n"
        row = next(r for r in view.build_view(state)["machines"] if r["key"] == peer["ID"])
        self.assertEqual(row["title"], "nasrm -rf ~[2J")
        self.assertEqual(row["copyName"], ["copy", "--", "nasrm -rf ~[2J"])
        self.assertEqual(model.display_host_name("\n\t", "box.example.ts.net."), "box")

    def test_line_separators_go_and_joiners_stay(self):
        """Line and paragraph separators are removed; joiners in emoji and scripts are kept."""
        self.assertEqual(model.display_host_name("a\u2028b\u2029c\x85d", ""), "abcd")
        self.assertEqual(model.display_host_name("dev\U0001F468\u200d\U0001F4BB", ""), "dev\U0001F468\u200d\U0001F4BB")
        self.assertEqual(model.display_host_name("\u0645\u06cc\u200c\u062e", ""), "\u0645\u06cc\u200c\u062e")

    def test_missing_addresses_give_no_copy_actions(self):
        """A machine without addresses has no copy actions."""
        state = support.fixture("connected")
        peer = next(p for p in state["status"]["Peer"].values() if p["HostName"] == "nas")
        peer["TailscaleIPs"] = []
        peer["DNSName"] = ""
        row = next(r for r in view.build_view(state)["machines"] if r["title"] == "nas")
        self.assertEqual(row["caption"], "")
        self.assertEqual((row["copyIpv4"], row["copyDns"]), (None, None))
        self.assertEqual([item["label"] for item in row["copy"]], ["nas"])

    def test_titles_and_counts(self):
        """The titles show the number of machines, with and without a filter."""
        result = build("connected")
        self.assertEqual(result["machinesTitle"], "MACHINES · 7")
        self.assertEqual(result["machinesFilteredTitle"], "MACHINES · %1 OF %2")
        self.assertEqual(result["machinesEmpty"], "")
        self.assertFalse(result["searchShown"])

    def test_search_is_shown_from_nine_machines(self):
        """The search box is shown from nine machines."""
        many = build("connected-many")
        self.assertEqual(len(many["machines"]), 10)
        self.assertTrue(many["searchShown"])
        state = support.fixture("connected-many")
        for key in list(state["status"]["Peer"])[-2:]:
            del state["status"]["Peer"][key]
        eight = view.build_view(state)
        self.assertEqual(len(eight["machines"]), 8)
        self.assertFalse(eight["searchShown"])

    def test_sorting_ignores_case(self):
        """Machines are sorted without regard to case."""
        state = support.fixture("connected")
        peers = state["status"]["Peer"].values()
        names = {"n2": "bravo", "n3": "Alpha", "n4": "charlie"}
        for peer in peers:
            peer["HostName"] = names.get(peer["ID"], peer["HostName"])
        rows = view.build_view(state)["machines"]
        self.assertEqual([t for t in titles(rows) if t in names.values()], ["Alpha", "bravo", "charlie"])

    def test_only_self_means_no_machines_found(self):
        """With only this device, no machines are found."""
        state = support.fixture("connected")
        state["status"]["Peer"] = {}
        result = view.build_view(state)
        self.assertEqual(titles(result["machines"]), ["laptop"])
        self.assertEqual(result["machinesEmpty"], "No machines found on this tailnet.")

    def test_not_connected_has_no_machines(self):
        """Without a connection there are no machines or exit nodes."""
        for name in ("stopped", "needs-login", "starting", "daemon-down"):
            result = build(name)
            self.assertEqual((result["machines"], result["exitNodes"]), ([], []), name)
            self.assertEqual(result["machinesTitle"], "MACHINES")

    def test_address_filters(self):
        """The address filters keep only IPv4 or only IPv6 addresses."""
        self.assertEqual(model.filter_ipv4(["fd7a:115c:a1e0::1", "100.64.0.1", None]), ["100.64.0.1"])
        self.assertEqual(model.filter_ipv6(["FD7A:115C:A1E0::1", "100.64.0.1"]), ["FD7A:115C:A1E0::1"])
        self.assertEqual((model.filter_ipv4(None), model.filter_ipv6(None)), ([], []))

    def test_display_host_name(self):
        """The display name is the host name, or the first DNS label."""
        self.assertEqual(model.display_host_name("box", "x.example.ts.net."), "box")
        self.assertEqual(model.display_host_name("", "x.example.ts.net."), "x")
        self.assertEqual(model.display_host_name("LocalHost", "y.example.ts.net"), "y")
        self.assertEqual(model.display_host_name("localhost", ""), "localhost")
        self.assertEqual(model.display_host_name("", ""), "Unknown")

    def test_mullvad_peer(self):
        """Mullvad peers are recognised by their names."""
        self.assertTrue(model.is_mullvad_peer({"DNSName": "se-sto-wg-001.mullvad.ts.net."}))
        self.assertTrue(model.is_mullvad_peer({"HostName": "SE-STO.MULLVAD.TS.NET"}))
        self.assertFalse(model.is_mullvad_peer({"HostName": "mullvad.ts.net", "DNSName": "a.example.ts.net."}))

    def test_elide(self):
        """Text is shortened to one line and cut at 140 characters."""
        self.assertEqual(model.elide(" a \n\t b  "), "a b")
        self.assertEqual(model.elide("x" * 140), "x" * 140)
        self.assertEqual(model.elide("x" * 141), "x" * 137 + "…")
        self.assertEqual(model.elide(None), "")


class ExitNodeTest(unittest.TestCase):
    """The exit-node rows."""

    def test_rows(self):
        """The exit node rows list the options, with the one in use marked."""
        rows = build("connected")["exitNodes"]
        self.assertEqual(titles(rows), ["gateway", "nas"])
        gateway, nas = rows
        self.assertEqual((gateway["key"], gateway["active"], gateway["hint"], gateway["args"]),
                         ("n6", True, "Disconnect", ["exit-node", "--none"]))
        self.assertEqual((nas["key"], nas["active"], nas["hint"], nas["args"]),
                         ("n5", False, "Connect", ["exit-node", "100.64.0.5"]))

    def test_the_one_in_use_stays_when_offline(self):
        """The exit node in use is listed even when it is offline."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            if peer["HostName"] == "gateway":
                peer["Online"] = False
        rows = view.build_view(state)["exitNodes"]
        self.assertEqual([(row["title"], row["active"]) for row in rows], [("gateway", True), ("nas", False)])

    def test_an_offline_option_is_left_out(self):
        """An offline exit node that is not in use is left out."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            if peer["HostName"] == "nas":
                peer["Online"] = False
        self.assertEqual(titles(view.build_view(state)["exitNodes"]), ["gateway"])

    def test_a_mullvad_node_in_use_is_listed(self):
        """The exit node in use stays listed when it is a Mullvad node, so it can be turned off."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            if peer["HostName"] == "gateway":
                peer["DNSName"] = "se-sto-wg-001.mullvad.ts.net."
        result = view.build_view(state)
        self.assertTrue(result["exitNodesShown"])
        self.assertIn(("gateway", True, ["exit-node", "--none"]),
                      [(row["title"], row["active"], row["args"]) for row in result["exitNodes"]])

    def test_the_one_in_use_stays_without_an_address(self):
        """The exit node in use is listed even when its entry has no IPv4 address."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            if peer["HostName"] == "gateway":
                peer["TailscaleIPs"] = []
        rows = view.build_view(state)["exitNodes"]
        self.assertIn(("gateway", ["exit-node", "--none"]), [(row["title"], row["args"]) for row in rows])

    def test_none_without_exit_nodes(self):
        """Without exit nodes there is nothing to list."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            peer["ExitNodeOption"] = peer["ExitNode"] = False
        self.assertEqual(view.build_view(state)["exitNodes"], [])


class SectionsShownTest(unittest.TestCase):
    """Whether the popup shows MACHINES and EXIT NODES."""

    def test_both_shown_when_connected(self):
        """Machines and exit nodes are both shown when connected."""
        result = build("connected")
        self.assertEqual((result["machinesShown"], result["exitNodesShown"]), (True, True))

    def test_exit_nodes_hidden_without_rows(self):
        """The exit node section is hidden when it has no rows."""
        state = support.fixture("connected")
        for peer in state["status"]["Peer"].values():
            peer["ExitNodeOption"] = peer["ExitNode"] = False
        self.assertFalse(view.build_view(state)["exitNodesShown"])

    def test_neither_shown_unless_connected(self):
        """Neither section is shown unless connected."""
        for name in ("needs-login", "stopped", "starting", "daemon-down"):
            result = build(name)
            self.assertEqual((name, result["machinesShown"], result["exitNodesShown"]), (name, False, False))

    def test_machines_shown_while_loading(self):
        """Machines are shown while the full status is still loading."""
        self.assertTrue(build("connected", light=True)["machinesShown"])


class AccountsTest(unittest.TestCase):
    """The connection rows."""

    def test_rows_in_tailscale_order(self):
        """Accounts are listed in the order Tailscale gives them."""
        result = build("accounts")
        self.assertTrue(result["accountsShown"])
        self.assertEqual(titles(result["accounts"]), ["work", "home.example.ts.net", "other@example.com"])
        self.assertEqual([row["selected"] for row in result["accounts"]], [False, True, False])
        self.assertEqual([row["key"] for row in result["accounts"]], ["1a2b", "3c4d", "5e6f"])
        self.assertEqual([row["args"] for row in result["accounts"]],
                         [["switch", "1a2b"], None, ["switch", "5e6f"]])
        self.assertEqual([row["renameArgs"] for row in result["accounts"]],
                         [["rename", "1a2b", "--"], ["rename", "3c4d", "--"], ["rename", "5e6f", "--"]])

    def test_hints(self):
        """Each connection row says what Enter does on it."""
        self.assertEqual([row["hint"] for row in build("accounts")["accounts"]],
                         ["Switch to this connection", "In use", "Switch to this connection"])

    def test_one_account_is_not_shown(self):
        """A single account is not shown."""
        result = build("connected")
        self.assertEqual(len(result["accounts"]), 1)
        self.assertFalse(result["accountsShown"])

    def test_accounts_are_listed_when_disconnected(self):
        """Accounts are listed when not connected."""
        self.assertEqual(len(build("stopped")["accounts"]), 1)

    def test_labels(self):
        """An account is labelled by nickname, then account, then tailnet."""
        label = model.account_label
        self.assertEqual(label({"nickname": "work", "account": "a@x", "tailnet": "t"}), "work")
        self.assertEqual(label({"nickname": "a@x", "account": "a@x", "tailnet": "t"}), "t")
        self.assertEqual(label({"nickname": "", "account": "a@x", "tailnet": ""}), "a@x")
        self.assertEqual(label({"nickname": "", "account": "", "tailnet": "", "id": "9z"}), "9z")
        self.assertEqual(label({}), "Unknown account")
        self.assertEqual(label(None), "Unknown account")

    def test_a_listing_failure_is_a_note(self):
        """A failure to list accounts is shown as a note."""
        state = support.fixture("accounts")
        state.update(accounts=None, accountsError="something broke\n badly")
        result = view.build_view(state)
        self.assertTrue(result["ok"])
        self.assertEqual(result["error"], "Could not list Tailscale connections: something broke badly")
        self.assertEqual(result["kind"], "connected")


class OperatorTest(unittest.TestCase):
    """The offer to make this account Tailscale's operator."""

    def test_offered_when_not_the_operator(self):
        """The offer to allow this account is made when it is not the operator."""
        result = build("not-operator")
        self.assertEqual(result["offer"], "operator")
        self.assertEqual(result["offerText"], "Allow this account to control Tailscale")
        self.assertEqual(result["offerHint"], "Asks for an administrator password once; then this account can turn "
                                              "Tailscale on and off and change its settings.")
        self.assertEqual(result["offerArgs"], ["allow-operator"])
        self.assertEqual(result["error"], "")
        self.assertTrue(result["ok"])

    def test_not_offered_to_the_operator(self):
        """The operator is not given the offer."""
        for name in ("connected", "accounts", "stopped"):
            self.assertEqual(build(name)["offer"], "", name)

    def test_offered_for_a_different_operator(self):
        """The offer is made when another account is the operator."""
        state = support.fixture("connected")
        state["prefs"]["OperatorUser"] = "someone"
        self.assertEqual(view.build_view(state)["offer"], "operator")

    def test_offered_when_the_profiles_are_denied_without_prefs(self):
        """The offer is made when the profiles are denied and no preferences are known."""
        state = support.fixture("not-operator")
        state["prefs"] = None
        self.assertEqual(view.build_view(state)["offer"], "operator")

    def test_not_offered_to_root(self):
        """root is not given the offer."""
        state = support.fixture("not-operator")
        state["user"] = "root"
        self.assertEqual(view.build_view(state)["offer"], "")

    def test_not_offered_when_unknown(self):
        """No offer is made when the operator is unknown."""
        state = copy.deepcopy(support.fixture("connected"))
        state["prefs"] = None
        self.assertEqual(view.build_view(state)["offer"], "")

    def test_not_offered_without_a_daemon(self):
        """No offer is made when the daemon is down."""
        self.assertEqual(build("daemon-down")["offer"], "")


if __name__ == "__main__":
    unittest.main()
