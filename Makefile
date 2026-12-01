# Makefile: test, install and package the Tailscale applet.
# SPDX-License-Identifier: GPL-3.0-or-later
#
#   make test               run the core's tests, then load the QuickShell
#                           applet in niwaniwa's image (skipped without podman
#                           or the image)
#   make install            install the core and the QuickShell applet under
#                           PREFIX (default ~/.local)
#   make install-core       the shared core: bin, core and fixtures in
#                           PREFIX/share/tailscale-applet, with the command
#                           PREFIX/bin/tailscale-applet linking to it
#   make install-quickshell the applet for QuickShell bars that load bar
#                           applets from share/quickshell/bar-applets, such as
#                           niwaniwa's
#   make dist               build the source archive
#                           build/dist/tailscale-applet-VERSION.tar.gz
#   make clean              remove build/
#
# DESTDIR is put in front of every installed path, for packaging. The version
# is the one in core/tailscale_applet/__init__.py.

VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' core/tailscale_applet/__init__.py)
PREFIX ?= $(HOME)/.local
DESTDIR ?=
CORE_DIR := $(DESTDIR)$(PREFIX)/share/tailscale-applet
QUICKSHELL_DIR := $(DESTDIR)$(PREFIX)/share/quickshell/bar-applets/tailscale
BUILD := build
DIST := $(BUILD)/dist
# The interpreter named in the first line of the installed command.
PYTHON_INTERPRETER ?= /usr/bin/python3

.PHONY: test install install-core install-quickshell dist clean

test:
	python3 -m unittest discover -s tests
	tests/quickshell-load.sh

install: install-core install-quickshell

install-core:
	rm -rf $(CORE_DIR)/bin $(CORE_DIR)/core $(CORE_DIR)/fixtures
	mkdir -p $(CORE_DIR) $(DESTDIR)$(PREFIX)/bin
	cp -r bin core fixtures $(CORE_DIR)/
	find $(CORE_DIR) -name __pycache__ -type d -prune -exec rm -rf {} +
	sed -i '1s|^#!/usr/bin/env python3$$|#!$(PYTHON_INTERPRETER)|' $(CORE_DIR)/bin/tailscale-applet
	ln -srf $(CORE_DIR)/bin/tailscale-applet $(DESTDIR)$(PREFIX)/bin/tailscale-applet

install-quickshell:
	rm -rf $(QUICKSHELL_DIR)
	mkdir -p $(QUICKSHELL_DIR)
	cp -r quickshell/* $(QUICKSHELL_DIR)/

dist:
	rm -rf $(DIST)
	mkdir -p $(DIST)
	tar --exclude=./.git --exclude=./build --exclude=./.project \
		--exclude=__pycache__ --sort=name --owner=0 --group=0 --numeric-owner \
		--transform 's,^\.,tailscale-applet-$(VERSION),' \
		-czf $(DIST)/tailscale-applet-$(VERSION).tar.gz .

clean:
	rm -rf $(BUILD)
