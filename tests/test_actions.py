# test_actions.py: tests of the actions, against stand-in commands that log their arguments.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Each action, run in process with stand-in tailscale, wl-copy, xdg-open,
pkexec and notify-send first on the PATH, and through the command line for
--notify."""

import json
import time
import unittest
from unittest import mock

import support
from tailscale_applet import actions, tailscale
from tailscale_applet.tailscale import CommandError

PROFILES = json.dumps([
    {"id": "p1", "nickname": "home", "tailnet": "home.example.ts.net", "account": "user@example.com", "selected": True},
    {"id": "p2", "nickname": "", "tailnet": "work.example.ts.net", "account": "user@example.com", "selected": False},
])
LINK = "https://login.tailscale.com/a/0123456789abcd"
DENIED = "Access denied: profiles access denied"


def status_json(state, link=""):
    """A `tailscale status --json` answer in the backend STATE."""
    return json.dumps({"BackendState": state, "AuthURL": link})


class ActionTestCase(support.CheckedTestCase):
    """A test case with stand-in commands in force."""

    def setUp(self):
        super().setUp()
        self.fake = support.FakeTools().use(self)
        self.fake.set("tailscale", sub="switch_--list", output=PROFILES)
        self.fake.set("tailscale", sub="status", output=status_json("Running"))

    def error(self, function, *args):
        """The reason the action FUNCTION with ARGS failed with."""
        with self.assertRaises(CommandError) as caught:
            function(*args)
        return str(caught.exception)


class ToggleTest(ActionTestCase):
    """toggle, up, down."""

    def test_running_goes_down(self):
        self.assertEqual(actions.toggle(), "Tailscale is off")
        self.assertEqual(self.fake.calls(), ["tailscale status --json --peers=false", "tailscale down"])

    def test_stopped_goes_up(self):
        self.fake.set("tailscale", sub="status", output=status_json("Stopped"))
        self.assertEqual(actions.toggle(), "Tailscale is on")
        self.assertEqual(self.fake.calls()[-1], "tailscale up")

    def test_needs_login_logs_in(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin", LINK))
        self.assertEqual(actions.toggle(), "Opened the login page in your browser")
        self.assertEqual(self.fake.calls()[-1], f"xdg-open {LINK}")

    def test_unreadable_status_goes_up(self):
        self.fake.set("tailscale", sub="status", output="not json")
        self.assertEqual(actions.toggle(), "Tailscale is on")

    def test_up_and_down(self):
        self.assertEqual(actions.up(), "Tailscale is on")
        self.assertEqual(actions.down(), "Tailscale is off")
        self.assertEqual(self.fake.calls(), ["tailscale up", "tailscale down"])

    def test_failure_gives_the_cli_text(self):
        self.fake.set("tailscale", sub="down", output="no luck\n  at all", exit_code=1)
        self.assertEqual(self.error(actions.down), "no luck at all")

    def test_access_denied_points_to_the_offer(self):
        self.fake.set("tailscale", sub="up", output="Access Denied: nope", exit_code=1)
        reason = self.error(actions.up)
        self.assertTrue(reason.startswith(actions.ACCESS_DENIED + ". "), reason)
        self.assertTrue(reason.endswith("Access Denied: nope"), reason)

    def test_timeout(self):
        self.fake.set("tailscale", sub="up", sleep=2)
        with mock.patch.object(tailscale, "ACTION_TIMEOUT", 0.3):
            started = time.monotonic()
            self.assertEqual(self.error(actions.up), "tailscale did not finish within 0.3 s")
        self.assertLess(time.monotonic() - started, 5)

    def test_missing_command(self):
        fake = support.FakeTools(on_path=False).use(self)
        self.assertEqual(self.error(actions.up), "Tailscale CLI is not installed or not on PATH.")
        self.assertEqual(fake.calls(), [])


class LoginTest(ActionTestCase):
    """login."""

    def test_opens_the_link_the_status_holds(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin", LINK))
        self.assertEqual(actions.login(), "Opened the login page in your browser")
        self.assertEqual(self.fake.calls(), ["tailscale status --json --peers=false", f"xdg-open {LINK}"])

    def test_opens_the_link_up_prints(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin"))
        self.fake.set("tailscale", sub="up", output=f"\nTo authenticate, visit:\n\n\t{LINK}\n")
        self.assertEqual(actions.login(), "Opened the login page in your browser")
        self.assertEqual(self.fake.calls()[-2:], ["tailscale up", f"xdg-open {LINK}"])

    def test_stops_waiting_once_the_link_is_found(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin"))
        self.fake.set("tailscale", sub="up", output=f"visit {LINK}\n", sleep=2)
        started = time.monotonic()
        self.assertEqual(actions.login(), "Opened the login page in your browser")
        self.assertLess(time.monotonic() - started, 1.5)

    def test_up_finishing_without_a_link(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin"))
        self.assertEqual(actions.login(), "Tailscale is on")
        self.assertNotIn("xdg-open", " ".join(self.fake.calls()))

    def test_up_failing_without_a_link(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin"))
        self.fake.set("tailscale", sub="up", output="boom", exit_code=1)
        self.assertEqual(self.error(actions.login), "boom")

    def test_no_link_in_time(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin"))
        self.fake.set("tailscale", sub="up", output="starting\n", sleep=3)
        with mock.patch.object(actions, "LOGIN_WAIT", 0.4):
            self.assertEqual(self.error(actions.login), "Tailscale login link not available yet")

    def test_a_link_that_is_not_http_is_not_opened(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin", "javascript:alert(1)"))
        actions.login()
        self.assertNotIn("xdg-open", " ".join(self.fake.calls()))

    def test_a_browser_left_running_does_not_hold_up_the_action(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin", LINK))
        self.fake.linger("xdg-open", 5)
        started = time.monotonic()
        self.assertEqual(actions.login(), "Opened the login page in your browser")
        self.assertLess(time.monotonic() - started, 3)

    def test_xdg_open_failure(self):
        self.fake.set("tailscale", sub="status", output=status_json("NeedsLogin", LINK))
        self.fake.set("xdg-open", output="no browser", exit_code=3)
        self.assertEqual(self.error(actions.login), "no browser")


class ProfileTest(ActionTestCase):
    """switch and rename."""

    def test_switch(self):
        self.assertEqual(actions.switch("p2"), "Switched to work.example.ts.net")
        self.assertEqual(self.fake.calls(), ["tailscale switch --list --json", "tailscale switch p2"])

    def test_switch_failure(self):
        self.fake.set("tailscale", sub="switch_p2", output="no such profile", exit_code=1)
        self.assertEqual(self.error(actions.switch, "p2"), "no such profile")

    def test_an_id_cannot_pass_for_an_option(self):
        for bad in ("--list", "-x", "", "a b", "a;b"):
            self.assertEqual(self.error(actions.switch, bad), f"Not a connection ID: {bad}")
            self.assertEqual(self.error(actions.rename, bad, "x"), f"Not a connection ID: {bad}")
        self.assertEqual(self.fake.calls(), [])

    def test_rename_the_selected_connection(self):
        self.assertEqual(actions.rename("p1", "  Office "), "Renamed to Office")
        self.assertEqual(self.fake.calls(), ["tailscale switch --list --json", "tailscale set --nickname=Office"])

    def test_rename_another_connection_switches_and_back(self):
        self.assertEqual(actions.rename("p2", "Office"), "Renamed to Office")
        self.assertEqual(self.fake.calls(), ["tailscale switch --list --json", "tailscale switch p2",
                                             "tailscale set --nickname=Office", "tailscale switch p1"])

    def test_a_failed_rename_still_switches_back(self):
        self.fake.set("tailscale", sub="set", output="rename failed", exit_code=1)
        self.assertEqual(self.error(actions.rename, "p2", "Office"), "rename failed")
        self.assertEqual(self.fake.calls()[-2:], ["tailscale set --nickname=Office", "tailscale switch p1"])

    def test_a_failed_switch_skips_the_rename_and_still_switches_back(self):
        self.fake.set("tailscale", sub="switch_p2", output="cannot switch", exit_code=1)
        self.assertEqual(self.error(actions.rename, "p2", "Office"), "cannot switch")
        self.assertEqual(self.fake.calls()[-2:], ["tailscale switch p2", "tailscale switch p1"])

    def test_the_first_failure_wins_over_a_failed_switch_back(self):
        self.fake.set("tailscale", sub="set", output="rename failed", exit_code=1)
        self.fake.set("tailscale", sub="switch_p1", output="back failed", exit_code=1)
        self.assertEqual(self.error(actions.rename, "p2", "Office"), "rename failed")

    def test_a_failed_switch_back_is_reported(self):
        self.fake.set("tailscale", sub="switch_p1", output="back failed", exit_code=1)
        self.assertEqual(self.error(actions.rename, "p2", "Office"), "back failed")

    def test_empty_name(self):
        self.assertEqual(self.error(actions.rename, "p1", "   "), "The name is empty")
        self.assertEqual(self.fake.calls(), [])

    def test_unknown_connection(self):
        self.assertEqual(self.error(actions.rename, "zz", "x"), "No such connection")

    def test_a_name_that_looks_like_an_option_stays_one_argument(self):
        actions.rename("p1", "--accept-routes")
        self.assertEqual(self.fake.calls()[-1], "tailscale set --nickname=--accept-routes")

    def test_access_denied_listing(self):
        self.fake.set("tailscale", sub="switch_--list", output=DENIED, exit_code=1)
        reason = self.error(actions.rename, "p1", "x")
        self.assertTrue(reason.startswith(actions.ACCESS_DENIED), reason)


class ExitNodeTest(ActionTestCase):
    """exit-node."""

    PEERS = {"Peer": {"nodekey:1": {"HostName": "nas", "DNSName": "nas.example.ts.net.",
                                    "TailscaleIPs": ["100.64.0.5", "fd7a:115c:a1e0::5"]}}}

    def test_use_a_node(self):
        self.fake.set("tailscale", sub="status", output=json.dumps(self.PEERS))
        self.assertEqual(actions.exit_node("100.64.0.5"), "Using exit node nas")
        self.assertEqual(self.fake.calls(), ["tailscale status --json", "tailscale set --exit-node=100.64.0.5"])

    def test_an_unknown_node_is_named_by_its_address(self):
        self.assertEqual(actions.exit_node("100.64.0.77"), "Using exit node 100.64.0.77")

    def test_none(self):
        self.assertEqual(actions.exit_node("--none"), "Exit node off")
        self.assertEqual(self.fake.calls(), ["tailscale set --exit-node="])

    def test_only_an_ipv4_address_is_taken(self):
        for bad in ("nas", "--advertise-exit-node", "100.64.0", "fd7a:115c:a1e0::5"):
            self.assertEqual(self.error(actions.exit_node, bad), f"Not an IPv4 address: {bad}")
        self.assertEqual(self.fake.calls(), [])

    def test_failure(self):
        self.fake.set("tailscale", sub="set", output="can't use it", exit_code=1)
        self.assertEqual(self.error(actions.exit_node, "100.64.0.5"), "can't use it")


class OperatorTest(ActionTestCase):
    """allow-operator."""

    def test_asks_pkexec(self):
        with mock.patch.object(tailscale, "current_user", return_value="user"):
            self.assertEqual(actions.allow_operator(), "This account can now control Tailscale")
        self.assertEqual(self.fake.calls(), ["pkexec tailscale set --operator=user"])

    def test_waits_for_the_password(self):
        self.fake.set("pkexec", sleep=1)
        started = time.monotonic()
        with mock.patch.object(tailscale, "ACTION_TIMEOUT", 0.2), mock.patch.object(tailscale, "current_user",
                                                                                      return_value="user"):
            actions.allow_operator()
        self.assertGreater(time.monotonic() - started, 0.9)

    def test_refused_password(self):
        self.fake.set("pkexec", output="Error: Not authorized", exit_code=127)
        with mock.patch.object(tailscale, "current_user", return_value="user"):
            self.assertEqual(self.error(actions.allow_operator), "Error: Not authorized")

    def test_invalid_user_names(self):
        for bad in ("", "-x", "a b", "a;b", "$(x)", ".hidden", "x\ny"):
            with self.subTest(bad), mock.patch.object(tailscale, "current_user", return_value=bad):
                self.assertEqual(self.error(actions.allow_operator), f"Not a usable account name: {bad}")
        self.assertEqual(self.fake.calls(), [])

    def test_valid_user_names(self):
        for good in ("user", "_apt", "a.b-c", "user1"):
            with self.subTest(good), mock.patch.object(tailscale, "current_user", return_value=good):
                actions.allow_operator()
        self.assertEqual(len(self.fake.calls()), 4)


class CopyTest(ActionTestCase):
    """copy."""

    def test_text_goes_to_standard_input(self):
        self.fake.keep_stdin("wl-copy")
        self.assertEqual(actions.copy("100.64.0.1"), "Copied 100.64.0.1")
        self.assertEqual(self.fake.calls(), ["wl-copy"])
        self.assertEqual(self.fake.stdin("wl-copy"), "100.64.0.1")

    def test_text_that_looks_like_an_option_is_not_an_argument(self):
        self.fake.keep_stdin("wl-copy")
        actions.copy("--version")
        self.assertEqual(self.fake.calls(), ["wl-copy"])

    def test_the_clipboard_owner_left_running_does_not_hold_up_the_action(self):
        self.fake.linger("wl-copy", 5)
        started = time.monotonic()
        self.assertEqual(actions.copy("100.64.0.1"), "Copied 100.64.0.1")
        self.assertLess(time.monotonic() - started, 3)

    def test_failure(self):
        self.fake.set("wl-copy", output="no display", exit_code=1)
        self.assertEqual(self.error(actions.copy, "x"), "no display")

    def test_missing_wl_copy(self):
        support.FakeTools(on_path=False).use(self)
        self.assertEqual(self.error(actions.copy, "x"), "wl-copy is not installed or not on PATH.")


class NotifyTest(ActionTestCase):
    """--notify, through the command line."""

    def test_a_failure_is_notified_and_printed(self):
        self.fake.set("tailscale", sub="down", output="no luck", exit_code=1)
        done = self.fake.run_cli("--notify", "down")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, "", "no luck\n"))
        self.assertEqual(self.fake.calls()[-1], "notify-send --app-name=tailscale-applet -- Tailscale no luck")

    def test_no_notification_without_the_option(self):
        self.fake.set("tailscale", sub="down", exit_code=1, output="no luck")
        self.fake.run_cli("down")
        self.assertNotIn("notify-send", " ".join(self.fake.calls()))

    def test_no_notification_on_success(self):
        done = self.fake.run_cli("--notify", "down")
        self.assertEqual((done.returncode, done.stdout), (0, "Tailscale is off\n"))
        self.assertNotIn("notify-send", " ".join(self.fake.calls()))

    def test_a_broken_notify_send_changes_nothing(self):
        self.fake.set("tailscale", sub="down", output="no luck", exit_code=1)
        self.fake.set("notify-send", exit_code=1)
        done = self.fake.run_cli("--notify", "down")
        self.assertEqual((done.returncode, done.stderr), (1, "no luck\n"))


if __name__ == "__main__":
    unittest.main()
