#!/usr/bin/env python3
"""Hitni izlaz iz gost rezima: Ctrl+Shift+Delete na bilo kojoj tastaturi -> "gost stop".
Cita tastature direktno iz /dev/input (korisnik je u grupi input), pa radi i dok gost
(remote-viewer u kiosk rezimu) drzi celu tastaturu za sebe."""
import os
import re
import select
import struct
import subprocess
import time

GOST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gost")
EV_KEY = 1
CTRL, SHIFT, DELETE = {29, 97}, {42, 54}, 111  # levi/desni Ctrl, levi/desni Shift, Delete
FMT = "llHHi"  # struct input_event: vreme (2 x long), tip, kod, vrednost
VEL = struct.calcsize(FMT)


def tastature():
    """/dev/input/eventN svih tastatura; virtuelne (ydotool = Jarvis) se preskacu."""
    with open("/proc/bus/input/devices") as f:
        blokovi = f.read().split("\n\n")
    return [f"/dev/input/event{m[1]}" for b in blokovi
            if "kbd" in b and "ydotool" not in b and (m := re.search(r"\bevent(\d+)", b))]


def kombinacija(drzi):
    return DELETE in drzi and bool(drzi & CTRL) and bool(drzi & SHIFT)


assert kombinacija({29, 42, 111}) and kombinacija({97, 54, 111})
assert not kombinacija({29, 111}) and not kombinacija({29, 42}) and not kombinacija({111})


def main():
    otvoreni, drzi, skenirano = {}, set(), 0.0  # otvoreni: putanja -> fd
    while True:
        if time.time() - skenirano > 5:  # Bluetooth tastatura ume da se odvoji i vrati
            for p in tastature():
                if p not in otvoreni:
                    try:
                        otvoreni[p] = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
                    except OSError:
                        pass
            skenirano = time.time()
        spremni, _, _ = select.select(list(otvoreni.values()), [], [], 1)
        for fd in spremni:
            try:
                data = os.read(fd, VEL * 64)
            except OSError:  # tastatura odvojena
                otvoreni = {p: f for p, f in otvoreni.items() if f != fd}
                os.close(fd)
                continue
            for i in range(0, len(data) - VEL + 1, VEL):
                _, _, tip, kod, vrednost = struct.unpack_from(FMT, data, i)
                if tip != EV_KEY:
                    continue
                if vrednost:  # 1 pritisnut, 2 ponavljanje
                    drzi.add(kod)
                else:
                    drzi.discard(kod)
                if vrednost == 1 and kombinacija(drzi):
                    print("Ctrl+Shift+Delete: gasim gosta", flush=True)
                    # poseban unit: "gost stop" gasi i ovaj proces
                    subprocess.run(["systemd-run", "--user", "--collect", GOST, "stop"])
                    drzi.clear()


if __name__ == "__main__":
    main()
