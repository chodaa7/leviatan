#!/usr/bin/env python3
"""Precice TVOG GNOME-a dok radi gost. Bez ovoga npr. Ctrl+Alt+T iz gosta otvori tvoj terminal
(remote-viewer ne drzi tastaturu kad je fokus na jednom monitoru, a mis na drugom).
  precice.py iskljuci FAJL   sacuva sve precice (i Super) u FAJL, pa ih iskljuci
  precice.py vrati FAJL      vrati sacuvane i obrise FAJL"""
import json
import os
import sys

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

SHEME = ["org.gnome.desktop.wm.keybindings", "org.gnome.shell.keybindings",
         "org.gnome.mutter.keybindings", "org.gnome.mutter.wayland.keybindings",  # i Super+Escape
         "org.gnome.settings-daemon.plugins.media-keys"]
PRAZNO = {"as": GLib.Variant("as", []), "s": GLib.Variant("s", "")}

assert GLib.Variant.parse(None, GLib.Variant("as", []).print_(True), None, None).unpack() == []


def kljucevi():
    for sh in SHEME:
        g = Gio.Settings.new(sh)
        for k in g.props.settings_schema.list_keys():
            if g.get_value(k).get_type_string() in PRAZNO:  # preskace npr. volume-step (broj)
                yield g, f"{sh} {k}", k
    yield Gio.Settings.new("org.gnome.mutter"), "org.gnome.mutter overlay-key", "overlay-key"


def iskljuci(fajl):
    if os.path.exists(fajl):  # vec iskljucene (npr. racunar ugasen u gost rezimu): ne prepisuj prave praznim
        return
    svi = list(kljucevi())
    # None = podrazumevana vrednost, pri vracanju samo reset
    sacuvano = {ime: (u.print_(True) if (u := g.get_user_value(k)) is not None else None)
                for g, ime, k in svi}
    with open(fajl + ".tmp", "w") as f:
        json.dump(sacuvano, f, indent=0)
    os.replace(fajl + ".tmp", fajl)  # prvo na disk, pa tek onda brisi precice
    for g, _, k in svi:
        g.set_value(k, PRAZNO[g.get_value(k).get_type_string()])
    Gio.Settings.sync()


def vrati(fajl):
    if not os.path.exists(fajl):
        return
    with open(fajl) as f:
        sacuvano = json.load(f)
    for g, ime, k in kljucevi():
        if ime in sacuvano:
            v = sacuvano[ime]
            g.reset(k) if v is None else g.set_value(k, GLib.Variant.parse(None, v, None, None))
    Gio.Settings.sync()
    os.remove(fajl)


if __name__ == "__main__":
    {"iskljuci": iskljuci, "vrati": vrati}[sys.argv[1]](sys.argv[2])
