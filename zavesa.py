#!/usr/bin/env python3
"""Crna zavesa za gost rezim.
  zavesa.py            crni prozor preko celog ekrana na svakom monitoru, dok ga ne ugase (SIGTERM)
  zavesa.py --cekaj    ceka (do 60 s) da gost ukljuci oba ekrana; do tada QEMU na neukljucenom
                       ekranu crta "Display output is not active." (slika 640x480)"""
import json
import os
import signal
import socket
import sys
import time

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
QMP = os.path.join(RUN, "leviatan-qmp.sock")
NEUKLJUCEN = (640, 480)  # velicina QEMU-ove slike za ekran koji gost jos nije ukljucio


def png_velicina(putanja):
    with open(putanja, "rb") as f:
        zaglavlje = f.read(24)  # PNG: potpis 8 B, IHDR duzina+tip 8 B, pa sirina i visina
    return int.from_bytes(zaglavlje[16:20], "big"), int.from_bytes(zaglavlje[20:24], "big")


def ekran(head):
    """Velicina slike gostovog ekrana `head` preko QMP-a, ili None ako QEMU jos ne odgovara."""
    slika = os.path.join(RUN, f"leviatan-ekran{head}.png")
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(QMP)
            f = s.makefile("rw")
            f.readline()
            for c in ({"execute": "qmp_capabilities"},
                      {"execute": "screendump", "arguments": {
                          "filename": slika, "format": "png", "device": "ekran", "head": head}}):
                f.write(json.dumps(c) + "\n")
                f.flush()
                while True:
                    r = json.loads(f.readline())
                    if "return" in r or "error" in r:
                        break
            return png_velicina(slika) if "return" in r else None
    except (OSError, ValueError):
        return None


def cekaj(rok=60):
    kraj = time.time() + rok
    while time.time() < kraj:
        velicine = [ekran(0), ekran(1)]
        if all(v and v != NEUKLJUCEN for v in velicine):
            return True
        time.sleep(0.5)
    return False  # posle roka svejedno pusti prozor; bolje natpis nego zaglavljen crn ekran


def zavesa():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk
    css = Gtk.CssProvider()
    css.load_from_data(b"window { background-color: #000; }")
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    ekran_ = Gdk.Screen.get_default()
    for i in range(Gdk.Display.get_default().get_n_monitors()):
        w = Gtk.Window(title="Leviatan zavesa")
        w.set_decorated(False)
        w.show()
        w.fullscreen_on_monitor(ekran_, i)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    Gtk.main()


if __name__ == "__main__":
    if sys.argv[1:] == ["--cekaj"]:
        sys.exit(0 if cekaj() else 1)
    zavesa()
