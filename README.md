# tailscale-applet

Tailscale in the desktop's top bar. It shows this device and the machines on
your tailnet with their addresses, turns Tailscale on and off, picks an exit
node, switches between accounts and copies an address. It looks and works like
Omarchy's Tailscale widget, with this device listed first. The first front-end
is for [QuickShell](https://quickshell.org) bars that load bar applets, such
as niwaniwa's.

A small Python program in `core/` reads Tailscale's state, decides what it
means and runs the actions. The front-end only draws what the core reports.

## Install

Fedora: install the RPM from the
[releases](https://github.com/YardQuit/tailscale-applet/releases). It needs
`tailscale` and `quickshell`; QuickShell is not in Fedora's repositories, so
install it from elsewhere first.

From source, with Python 3, `tailscale`, `wl-clipboard`, `xdg-utils`,
`libnotify` and `polkit` installed:

```sh
make install
```

This installs under `~/.local`: the command `tailscale-applet`, which must be
on the `PATH` of the bar, and the applet in
`~/.local/share/quickshell/bar-applets/tailscale`. Use `PREFIX=/usr` for a
system-wide install, and restart the bar afterwards.

## Use

- Left click on the bar icon opens and closes the popup; right click turns
  Tailscale on or off; middle click refreshes at once.
- In the popup, the switch at the top turns Tailscale on or off. Click a
  machine to see its addresses and click an address to copy it. Click an exit
  node to use it, and again to stop. With several accounts, click one to
  switch to it.
- Keys: Down or `j` and Up or `k` move the cursor, Enter or Space act on the
  row, Esc closes, `t` turns Tailscale on or off, `r` refreshes, `c`, `n` and
  `d` copy the IPv4 address, the name and the DNS name of the machine under
  the cursor, `e` renames the connection under the cursor, and `/` searches
  the machines.

### Allow this account to control Tailscale

Tailscale only lets root and its "operator" turn it on and off. When your
account is neither, the popup shows "Allow this account to control
Tailscale". It asks for an administrator password once and runs
`tailscale set --operator=YOUR_USER`.

## Development

| Folder | Holds |
|---|---|
| `core/tailscale_applet/` | The core: reading Tailscale, its view and actions |
| `bin/` | The core's command, `tailscale-applet` |
| `fixtures/` | Saved states for previews and tests (example data only) |
| `quickshell/` | The QuickShell applet |
| `tests/` | The tests |
| `packaging/` | The Fedora spec and `build.sh` |

```sh
make test        # the core's tests, then the QuickShell load check
make dist        # build/dist/tailscale-applet-VERSION.tar.gz (tracked files)
make install     # install under ~/.local
```

`tests/quickshell-load.sh` loads the applet in niwaniwa's container image and
skips itself without podman or the image.

To see a view without running Tailscale, print a saved state:

```sh
bin/tailscale-applet status --preview connected
```

The names are the files in `fixtures/`. To work on the QuickShell applet, run
`make install` after each change and restart the bar; niwaniwa loads the
applet in `~/.local/share/quickshell/bar-applets/` instead of the installed
one.

`packaging/build.sh fedora`, run as root in a fresh `fedora:45` container from
the top of a checkout, builds the source archive and the RPM into
`build/packages/fedora/` and checks the RPM. CI does this for every pull
request. The version is set in `core/tailscale_applet/__init__.py` (`make
version` prints it); the spec repeats it in `Version` and its newest
changelog entry, and a test checks that they match. Pushing a signed tag
`v<version>` on master publishes the source archive, the RPM, the source RPM
and their `SHA256SUMS`.

## Credits

The behaviour and much of the code in `core/tailscale_applet/model.py` come
from the Tailscale widget in
[Omarchy](https://github.com/basecamp/omarchy) (MIT). Listing this device
first follows
[namoran/omarchy-tailscale-self](https://github.com/namoran/omarchy-tailscale-self).
Tailscale is a trademark of Tailscale Inc.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE). The code adapted from Omarchy is
under the MIT licence, in [LICENSES/MIT.txt](LICENSES/MIT.txt).
