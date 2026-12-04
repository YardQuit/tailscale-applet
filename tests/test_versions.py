# test_versions.py: tests that the version is stated alike wherever it is kept.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The version is set in core/tailscale_applet/__init__.py; the packaging
states it again and must match."""

import pathlib
import re
import unittest

import support  # noqa: F401  (puts core/ on the path)
from tailscale_applet import __version__

ROOT = pathlib.Path(__file__).resolve().parent.parent


class VersionTest(unittest.TestCase):
    """The version of the core."""

    def test_version_is_dotted_numbers(self):
        """The version is three dotted numbers."""
        self.assertRegex(__version__, r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_fedora_spec_matches_core(self):
        """The spec's Version and its newest %changelog entry state the core's version."""
        spec = (ROOT / "packaging" / "fedora" / "tailscale-applet.spec").read_text()
        self.assertRegex(spec, rf"(?m)^Version: +{re.escape(__version__)}$")
        release = re.search(r"(?m)^Release: +(\d+)", spec).group(1)
        newest = re.search(r"(?m)^%changelog\n\*.* - (\S+)$", spec).group(1)
        self.assertEqual(newest, f"{__version__}-{release}")


if __name__ == "__main__":
    unittest.main()
