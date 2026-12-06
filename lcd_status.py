#!/usr/bin/env python3
"""Salje vreme i trenutnu pesmu (playerctl) na RFID Hub LCD preko USB serijskog porta.
Linije ka Arduinu: "T21:34" i "P1Izvodjac - Pesma" (1 svira, 0 pauza, - nista).
Sve sto Arduino posalje (npr. ocitane kartice) ispisuje se na stdout."""
import os
import re
import subprocess
import sys
import time
import unicodedata

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"


def ascii_lcd(s):
    # LCD 1602 nema c/s/z/dj sa kvacicom: "Đorđe Balašević" -> "Djordje Balasevic"
    s = s.replace("đ", "dj").replace("Đ", "Dj")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()[:48]


zadnji_plejer = None  # plejer koji je poslednji svirao (last playback)


def izaberi(redovi, zadnji):
    """redovi: [(plejer, status, tekst)]. Svira: Spotify ima prednost, pa bilo koji drugi.
    Nista ne svira: poslednji koji je svirao, inace Spotify, inace prvi. Vraca (plejer, kod, tekst)."""
    def spotify_prvi(r):
        return not r[0].startswith("spotify")
    sviraju = sorted((r for r in redovi if r[1] == "Playing"), key=spotify_prvi)
    if sviraju:
        return sviraju[0][0], "1", sviraju[0][2]
    pauza = sorted(redovi, key=lambda r: (r[0] != zadnji, spotify_prvi(r)))
    if pauza:
        return pauza[0][0], "0", pauza[0][2]
    return None, "-", ""


def pesma():
    global zadnji_plejer
    try:
        out = subprocess.run(
            ["playerctl", "-a", "metadata", "--format",
             "{{playerName}}\t{{status}}\t{{artist}}\t{{title}}"],
            capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "-", ""
    redovi = []
    for r in out.splitlines():
        if r.count("\t") == 3:
            plejer, status, izvodjac, naslov = r.split("\t")
            redovi.append((plejer, status, ascii_lcd(f"{izvodjac} - {naslov}" if izvodjac else naslov)))
    plejer, kod, tekst = izaberi(redovi, zadnji_plejer)
    if kod == "1":
        zadnji_plejer = plejer
    return kod, tekst


_r = [("brave", "Paused", "FMA"), ("spotify", "Paused", "Pesma")]
assert izaberi(_r, None)[2] == "Pesma"                       # niko ne svira -> Spotify
assert izaberi(_r, "brave")[2] == "FMA"                      # ...osim ako je brave svirao poslednji
assert izaberi([("brave", "Playing", "FMA"), ("spotify", "Playing", "P")], None)[2] == "P"
assert izaberi([("brave", "Playing", "FMA"), ("spotify", "Paused", "P")], None)[1:] == ("1", "FMA")


assert ascii_lcd("Đorđe Balašević - Ćaletova pesma") == "Djordje Balasevic - Caletova pesma"


JARVIS_LOG = os.path.expanduser("~/jarvis/jarvis.log")


def jarvis_linija(red, st):
    """Jedna linija jarvis.log -> (cuo, radnja) za LCD ili None. st = {"cuo", "tag"} izmedju poziva.
    Prikazuje se samo kad Jarvis nesto uradi/odgovori, pa sum ("Ti: ..." bez akcije) ne izlazi na ekran."""
    red = red.replace("Slušam...", "").strip()
    m = re.match(r"(?:Ti|📱 Telefon): (.+)", red)
    if m:
        st["cuo"], st["tag"] = m[1], False
        return None
    if not st.get("cuo"):
        return None
    if red == "Razmišljam...":
        return st["cuo"], "Razmisljam..."
    m = re.match(r"\[([^\]]+)\]: (.*)", red)
    if m and not m[1].startswith(("odbačeno", "ignorisano")):
        st["tag"] = True
        return st["cuo"], f"{m[1]}: {m[2]}"
    m = re.match(r"AI \[[^\]]*\][^:]*: (.*)", red)
    if m:
        cuo, st["cuo"] = st["cuo"], None
        return None if st["tag"] else (cuo, m[1])  # radnja ima prednost nad izgovorenim odgovorom
    return None


_st = {}
assert jarvis_linija("Slušam...Ti: open spotify", _st) is None
assert jarvis_linija(" [POKREĆEM APP]: spotify", _st) == ("open spotify", "POKREĆEM APP: spotify")
assert jarvis_linija("AI [Lokalno] (govor 0.5s + komanda 0.1s): Opening Spotify", _st) is None
assert jarvis_linija(" [TELEFON]: server radi", _st) is None              # bez komande pre toga
assert jarvis_linija("Ti: what time is it", _st) is None
assert jarvis_linija("AI [jarvis-ai2:latest] (govor 1s + LLM 2s): It is ten.", _st) == ("what time is it", "It is ten.")
assert jarvis_linija("Slušam...Ti: some noise", _st) is None
assert jarvis_linija(" [ignorisano - nešto svira, reci 'Jarvis ...']: x", _st) is None


def jarvis_novo(f, st):
    """Nove linije iz jarvis.log od poslednjeg citanja; vraca poslednji (cuo, radnja) ili None."""
    if f.tell() > os.path.getsize(JARVIS_LOG):  # log obrisan/skracen: kreni od pocetka
        f.seek(0)
    zadnje = None
    for red in f.readlines():
        zadnje = jarvis_linija(red, st) or zadnje
    return zadnje


def main():
    jlog, jst = None, {}
    while True:
        try:
            with serial.Serial(PORT, 9600, timeout=0) as s:
                time.sleep(2)  # otvaranje porta resetuje Uno; sacekaj da se podigne
                buf = b""
                while True:
                    kod, tekst = pesma()
                    s.write(f"T{time.strftime('%H:%M')}\nP{kod}{tekst}\n".encode())
                    if jlog is None and os.path.exists(JARVIS_LOG):
                        jlog = open(JARVIS_LOG, encoding="utf-8", errors="replace")
                        jlog.seek(0, os.SEEK_END)  # samo novo, ne stara istorija
                    j = jarvis_novo(jlog, jst) if jlog else None
                    if j:
                        time.sleep(0.1)  # Uno ima 64 B prijemnog bafera; ne salji sve odjednom
                        s.write(f"J{ascii_lcd(j[0])}\n".encode())
                        time.sleep(0.1)
                        s.write(f"A{ascii_lcd(j[1])}\n".encode())
                        print(f"jarvis: {j[0]} -> {j[1]}", flush=True)
                    buf += s.read(256)
                    *redovi, buf = buf.split(b"\n")
                    for r in redovi:
                        print(r.decode(errors="replace").strip(), flush=True)
                    time.sleep(1)
        except serial.SerialException as e:  # Uno izvucen ili port zauzet (upload): probaj ponovo
            print(f"port: {e}", file=sys.stderr, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
