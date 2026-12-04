# test_cli.py: tests of the command line.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The status command (always exit 0, one JSON object), previews, argument
errors and the launcher, run as a program with stand-in commands."""

import json
import pathlib
import tempfile
import unittest

import support
from tailscale_applet import view

FIXTURES = sorted(path.stem for path in (support.ROOT / "fixtures").glob("*.json"))
STATUS = json.dumps({"BackendState": "Running", "Self": {"ID": "n1", "HostName": "laptop",
                                                         "DNSName": "laptop.example.ts.net.", "OS": "linux",
                                                         "TailscaleIPs": ["100.64.0.1"], "Online": True}})


class StatusTest(support.CheckedTestCase):
    """status."""

    def setUp(self):
        """Put the stand-in tools in force."""
        super().setUp()
        self.fake = support.FakeTools()
        self.addCleanup(self.fake.close)

    def status(self, *args):
        """Run `status` with ARGS; check that it exits 0 and prints one JSON object; return that object."""
        done = self.fake.run_cli("status", *args)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        self.assertEqual(len(done.stdout.splitlines()), 1)
        return json.loads(done.stdout)

    def test_every_preview(self):
        """Every preview prints one valid view, in full and light form."""
        self.assertGreaterEqual(len(FIXTURES), 8)
        for name in FIXTURES:
            for light in ([], ["--light"]):
                with self.subTest(name=name, light=bool(light)):
                    result = self.status("--preview", name, *light)
                    self.assertTrue(result["ok"])
                    self.assertEqual(result["light"], bool(light))
        self.assertEqual(self.fake.calls(), [])

    def test_preview_matches_the_view(self):
        """A preview gives the view built from the fixture of the same name."""
        self.assertEqual(self.status("--preview", "connected"), view.build_view(support.fixture("connected")))

    def test_unknown_previews(self):
        """Unknown preview names, and names that point elsewhere, are refused."""
        for name in ("nope", "../fixtures/connected", "", "a/b", "connected.json"):
            with self.subTest(name):
                result = self.status("--preview", name)
                self.assertFalse(result["ok"])
                self.assertEqual((result["kind"], result["error"]), ("unknown", f"No saved state named {name}".strip()))

    def test_fixture_file(self):
        """A fixture file is read from its path."""
        result = self.status("--fixture", str(support.ROOT / "fixtures" / "stopped.json"))
        self.assertEqual(result["kind"], "disconnected")

    def test_unreadable_fixtures(self):
        """A fixture file that is missing or not JSON is refused."""
        with tempfile.TemporaryDirectory() as folder:
            bad = pathlib.Path(folder) / "bad.json"
            bad.write_text("{not json")
            for path in (bad, pathlib.Path(folder) / "absent.json"):
                result = self.status("--fixture", str(path))
                self.assertEqual((result["ok"], result["kind"]), (False, "unknown"))
            bad.write_text("[1, 2]")
            self.assertFalse(self.status("--fixture", str(bad))["ok"])
            bad.write_text('{"status": {"BackendState": "Running", "Peer": [1]}}')
            self.assertFalse(self.status("--fixture", str(bad))["ok"])

    def test_missing_tailscale(self):
        """Without tailscale installed, status still answers."""
        fake = support.FakeTools(on_path=False)
        self.addCleanup(fake.close)
        done = fake.run_cli("status")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["kind"], "missing")

    def test_daemon_down(self):
        """A daemon that cannot be reached shows as down."""
        self.fake.set("tailscale", sub="status", output="failed to connect to local tailscaled", exit_code=1)
        result = self.status()
        self.assertEqual((result["kind"], result["error"]), ("unavailable", "failed to connect to local tailscaled"))
        self.assertEqual(self.fake.calls(), ["tailscale status --json"])

    def test_unparsable_status(self):
        """A status that is not JSON shows as an error."""
        self.fake.set("tailscale", sub="status", output="Tailscale is stopped.")
        result = self.status()
        self.assertEqual((result["ok"], result["kind"]), (False, "unknown"))

    def test_full_runs_three_commands(self):
        """The full status runs three commands."""
        self.fake.set("tailscale", sub="status", output=STATUS)
        self.fake.set("tailscale", sub="switch_--list", output="[]")
        self.fake.set("tailscale", sub="debug", output=json.dumps({"OperatorUser": "other"}))
        result = self.status()
        self.assertEqual(self.fake.calls(), ["tailscale status --json", "tailscale switch --list --json",
                                             "tailscale debug prefs"])
        self.assertEqual((result["kind"], result["title"]), ("connected", "laptop"))

    def test_light_runs_only_the_status(self):
        """The light status runs only the status command."""
        self.fake.set("tailscale", sub="status", output=STATUS)
        result = self.status("--light")
        self.assertEqual(self.fake.calls(), ["tailscale status --json --peers=false"])
        self.assertEqual((result["kind"], result["light"], result["machines"]), ("connected", True, []))

    def test_listing_failures_never_make_the_view_not_ok(self):
        """A failed listing never makes the view not ok."""
        self.fake.set("tailscale", sub="status", output=STATUS)
        self.fake.set("tailscale", sub="switch", output="not json at all")
        self.fake.set("tailscale", sub="debug", exit_code=1, output="no")
        result = self.status()
        self.assertTrue(result["ok"])
        self.assertEqual(result["error"], "Could not list Tailscale connections: Could not read the connections")

    def test_a_status_timeout_is_a_down_daemon(self):
        """A status that times out is taken as a down daemon."""
        from unittest import mock
        from tailscale_applet import tailscale
        self.fake.set("tailscale", sub="status", sleep=2)
        with mock.patch.object(tailscale, "STATUS_TIMEOUT", 0.3), mock.patch.dict("os.environ", self.fake.env):
            state = tailscale.collect()
        self.assertEqual(state["statusError"], "tailscale did not finish within 0.3 s")
        self.assertEqual(view.build_view(state)["kind"], "unavailable")


class ArgumentTest(support.CheckedTestCase):
    """Command line errors and the launcher."""

    def setUp(self):
        """Put the stand-in tools in force."""
        super().setUp()
        self.fake = support.FakeTools()
        self.addCleanup(self.fake.close)

    def test_argument_errors_exit_2_without_running_anything(self):
        """Bad arguments exit with 2 and run nothing."""
        for args in ([], ["frobnicate"], ["switch"], ["rename", "p1"], ["copy"], ["status", "--bogus"],
                     ["exit-node", "--bogus"]):
            with self.subTest(args):
                done = self.fake.run_cli(*args)
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, "")
        self.assertEqual(self.fake.calls(), [])

    def test_exit_node_needs_one_target(self):
        """exit-node takes exactly one target."""
        for args in (["exit-node"], ["exit-node", "--none", "100.64.0.5"]):
            done = self.fake.run_cli(*args)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertEqual(done.stderr, "Give an exit node's IPv4 address, or --none\n")

    def test_actions_print_one_line_or_the_reason(self):
        """An action prints one line, the result or the reason."""
        done = self.fake.run_cli("up")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "Tailscale is on\n", ""))
        self.fake.set("tailscale", sub="up", output="refused", exit_code=1)
        done = self.fake.run_cli("up")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, "", "refused\n"))

    def test_exit_node_none_and_copy_through_the_command_line(self):
        """exit-node `--none` and copy work through the command line."""
        self.assertEqual(self.fake.run_cli("exit-node", "--none").stdout, "Exit node off\n")
        self.assertEqual(self.fake.run_cli("copy", "--", "-x").stdout, "Copied -x\n")
        self.assertEqual(self.fake.calls(), ["tailscale set --exit-node=", "wl-copy"])

    def test_version(self):
        """`--version` prints the name and version."""
        done = self.fake.run_cli("--version")
        self.assertRegex(done.stdout, r"^tailscale-applet [0-9]+\.[0-9]+\.[0-9]+\n$")

    def test_launcher_is_executable(self):
        """The launcher file can be run."""
        self.assertTrue(support.CLI.stat().st_mode & 0o111)


if __name__ == "__main__":
    unittest.main()
