// The Nerd Font glyphs the popup draws, by name.
// SPDX-License-Identifier: GPL-3.0-or-later

.pragma library

// A Nerd Font glyph from its code point (those above U+FFFF need two UTF-16 units).
function glyph(codePoint) {
    return String.fromCodePoint(codePoint);
}

// The glyph for a machine's operating system, as the core's "os" field names it
// ("linux", "apple", "windows", "android" or "other").
function osGlyph(os) {
    switch (os) {
    case "linux": return glyph(0xF033D);
    case "apple": return glyph(0xF0035);
    case "windows": return glyph(0xF0372);
    case "android": return glyph(0xF0032);
    default: return glyph(0xF07C0);
    }
}

// Row glyphs for the other sections.
const account = glyph(0xEB01);
const exitNode = glyph(0xF11E2);
const authorize = glyph(0xF0483);
const rename = glyph(0xF03EB);
const copy = glyph(0xF018F);
