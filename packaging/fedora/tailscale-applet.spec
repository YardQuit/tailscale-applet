# tailscale-applet.spec: Fedora package of the Tailscale applet.
# SPDX-License-Identifier: GPL-3.0-or-later

Name:           tailscale-applet
Version:        0.1.1
Release:        1%{?dist}
Summary:        Tailscale machines and actions in the desktop's top bar
# The licence is GPL-3.0-or-later; core/tailscale_applet/model.py adapts code
# from Omarchy's Tailscale widget, which is MIT (LICENSES/MIT.txt).
License:        GPL-3.0-or-later AND MIT
URL:            https://github.com/YardQuit/tailscale-applet
# The archive make dist writes, published with each release.
Source0:        %{url}/releases/download/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  python3

Requires:       python3
Requires:       tailscale
# QuickShell is not in Fedora's own repositories.
Requires:       quickshell
Requires:       wl-clipboard
Requires:       xdg-utils
Requires:       libnotify
Requires:       polkit

%description
Tailscale in the desktop's top bar for QuickShell bars that load bar applets,
such as niwaniwa's: this machine and the tailnet's machines with their
addresses, turning Tailscale on and off, choosing an exit node, switching
accounts and copying an address.

%prep
%autosetup

%install
make install DESTDIR=%{buildroot} PREFIX=%{_prefix} PYTHON_INTERPRETER=%{python3}

%check
python3 -m unittest discover -s tests

%files
%license LICENSE LICENSES/MIT.txt
%doc README.md
%{_bindir}/tailscale-applet
%{_datadir}/%{name}/
%dir %{_datadir}/quickshell
%dir %{_datadir}/quickshell/bar-applets
%{_datadir}/quickshell/bar-applets/tailscale/

%changelog
* Fri Dec 04 2026 YardQuit <yardquit@pm.me> - 0.1.1-1
- Waiting for an admin's approval is shown as such; the switch turns
  Tailscale off instead of waiting on tailscale up.
- An exit node in use stays listed when it is a Mullvad node.
- Peer host names lose control characters; notifications escape markup.
- Opening the login page no longer waits for the browser.

* Tue Dec 01 2026 YardQuit <yardquit@pm.me> - 0.1.0-1
- First release.
