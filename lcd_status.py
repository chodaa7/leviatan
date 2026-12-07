#!/usr/bin/env python3
"""Salje vreme i trenutnu pesmu (playerctl) na RFID Hub LCD preko USB serijskog porta.
Linije ka Arduinu: "T21:34" i "P1Izvodjac - Pesma" (1 svira, 0 pauza, - nista).
Sve sto Arduino posalje (npr. ocitane kartice) ispisuje se na stdout.
Bela kartica je kljuc za zmaja cuvara: dok cuva, dodir misa/tastature zakljuca ekran i uslika kamerom."""
import os
import contextlib
import glob
import re
import sqlite3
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


BROWSERI = ("brave", "firefox", "chromium", "chrome", "vivaldi", "opera", "edge")


def naziv(plejer, izvodjac, naslov, album):
    """Sta ide na LCD. Spotify i ostali: "Izvodjac - Pesma". Browser: izvodjac samo kad je muzika
    (YouTube Music ima album, muzicki kanali su "... - Topic" / "...VEVO"); video/anime: samo naslov."""
    if plejer.startswith(BROWSERI):
        muzika = album or izvodjac.endswith(" - Topic") or "VEVO" in izvodjac
        if not muzika:
            # shortcut: cisti samo cest otpad anime sajtova; nov sajt sa drugim otpadom -> dodaj ovde
            naslov = re.sub(r"^Watch\s+", "", naslov, flags=re.I)
            naslov = re.sub(r"\s+(in HD|online|for free|eng(lish)? sub(bed)?)\b.*$", "", naslov, flags=re.I)
            return re.sub(r"\s+-\s+YouTube$", "", naslov)
        if " - " in naslov:  # spot "Izvodjac - Pesma (Official Video)": izvodjac je vec u naslovu
            return naslov
        izvodjac = re.sub(r"\s+-\s+Topic$|VEVO$", "", izvodjac)
    return f"{izvodjac} - {naslov}" if izvodjac else naslov


assert naziv("brave.instance1", "megaplay.buzz", "Watch Fullmetal Alchemist Episode 17 in HD Online for Free - Anikoto", "") \
    == "Fullmetal Alchemist Episode 17"
assert naziv("firefox", "MrBeast Gaming", "I Survived 100 Days in Minecraft", "") == "I Survived 100 Days in Minecraft"
assert naziv("brave", "Severina", "Tutorial", "Tutorial") == "Severina - Tutorial"           # YouTube Music
assert naziv("firefox.instance_1", "Jala Brat - Topic", "Godzilla", "") == "Jala Brat - Godzilla"
assert naziv("brave", "SeverinaVEVO", "Severina - Tutorial (Official Video)", "") \
    == "Severina - Tutorial (Official Video)"
assert naziv("brave", "SeverinaVEVO", "Tutorial", "") == "Severina - Tutorial"
assert naziv("spotify", "Jala Brat", "Godzilla", "GODZILLA") == "Jala Brat - Godzilla"


# Anime sajtovi (anikoto...) ne menjaju naslov stranice kad predjes na drugu epizodu u istom tabu,
# pa Brave javlja staru epizodu. Tacna je u adresi (.../watch/<ime>/ep-26), a nju Brave pamti u istoriji.
BRAVE_ISTORIJA = glob.glob(os.path.expanduser("~/.config/BraveSoftware/Brave-Browser/*/History"))


def ispravi_epizodu(naslov, url):
    """'Fullmetal Alchemist Episode 17' + '.../ep-26' -> 'Fullmetal Alchemist Episode 26'."""
    m = re.search(r"/ep-(\d+)", url or "")
    return re.sub(r"(Episode\s+)\d+", lambda x: x[1] + m[1], naslov, count=1) if m else naslov


def poslednja_adresa(ime):
    """Poslednja posecena Brave adresa '/watch/<ime-kao-slug>...' ili None. Samo citanje."""
    slug = re.sub(r"[^a-z0-9]+", "-", ime.lower()).strip("-")
    najnovija = (0, None)
    for baza in BRAVE_ISTORIJA:
        try:  # immutable: cita i dok Brave drzi bazu; nova adresa stize sa par sekundi zakasnjenja
            # closing(): "with connect()" samo zavrsava transakciju, ne zatvara bazu (curilo 1 fd/s)
            with contextlib.closing(sqlite3.connect(f"file:{baza}?immutable=1", uri=True)) as db:
                red = db.execute("SELECT last_visit_time, url FROM urls WHERE url LIKE ? "
                                 "ORDER BY last_visit_time DESC LIMIT 1", (f"%/watch/{slug}%",)).fetchone()
        except sqlite3.Error:
            continue
        if red and red[0] > najnovija[0]:
            najnovija = red
    return najnovija[1]


assert ispravi_epizodu("Fullmetal Alchemist Episode 17", "https://anikoto.cz/watch/fullmetal-alchemist-gtcli/ep-26") \
    == "Fullmetal Alchemist Episode 26"
assert ispravi_epizodu("Fullmetal Alchemist Episode 17", None) == "Fullmetal Alchemist Episode 17"
assert ispravi_epizodu("Neki video", "https://x/ep-3") == "Neki video"


def pesma():
    global zadnji_plejer
    try:
        out = subprocess.run(
            ["playerctl", "-a", "metadata", "--format",
             "{{playerName}}\t{{status}}\t{{artist}}\t{{title}}\t{{album}}"],
            capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "-", ""
    redovi = []
    for r in out.splitlines():
        if r.count("\t") == 4:
            plejer, status, izvodjac, naslov, album = r.split("\t")
            tekst = naziv(plejer, izvodjac, naslov, album)
            m = re.match(r"(.+?)\s+Episode\s+\d+", tekst) if plejer.startswith("brave") else None
            if m:
                tekst = ispravi_epizodu(tekst, poslednja_adresa(m[1]))
            redovi.append((plejer, status, ascii_lcd(tekst)))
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


# Zmaj cuvar: kartica-kljuc ukljucuje/iskljucuje cuvanje. Dok cuva, svaki dodir misa/tastature
# zakljuca ekran i uslika kamerom.
KLJUC_KARTICE = {"72 5A E4 20"}  # bela (Leviatan); druge kartice samo pokazu zmaja
SLIKE = os.path.join(subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True)
                     .stdout.strip() or os.path.expanduser("~/Pictures"), "Leviatan")
KAMERA = "/dev/video0"
ODLAZAK_S = 15   # posle ukljucivanja: vreme da se odmaknes od stola
PAUZA_UPADA = 60  # novi upad (i nova slika) najranije minut posle proslog


def neaktivan_s():
    """Sekunde bez misa/tastature (GNOME IdleMonitor); None ako se ne moze saznati."""
    try:
        out = subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor",
             "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
             "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"],
            capture_output=True, text=True, timeout=3).stdout
        return idle_iz_gdbus(out)
    except (OSError, subprocess.TimeoutExpired):
        return None


def idle_iz_gdbus(out):
    """'(uint64 29896,)' -> 29.896; pazi da ne uzme 64 iz 'uint64'."""
    m = re.search(r"(\d+),", out)
    return int(m[1]) / 1000 if m else None


assert idle_iz_gdbus("(uint64 29896,)\n") == 29.896
assert idle_iz_gdbus("") is None


def trajanje(sek):
    sek = int(sek)
    return f"{sek // 3600}h {sek // 60 % 60:02d}m" if sek >= 3600 else f"{sek // 60}m"


def hm(t):
    return time.strftime("%H:%M", time.localtime(t))


def cuvar_kartica(c, sad):
    """Dodir kljuca: ukljuci ili iskljuci cuvanje; vraca (gornji, donji) za LCD.
    None za ponovljeno citanje istog dodira (RC522 ume da procita karticu 2x u sekundi)."""
    if sad - c.get("dodir", -1e9) < 3:
        return None
    c["dodir"] = sad
    if not c["aktivan"]:
        c.update(aktivan=True, od=sad, upadi=[], zadnji_upad=0)
        return "Leviatan cuva", f"od {hm(sad)}"
    c["aktivan"] = False
    if c["upadi"]:
        return f"UPAD {len(c['upadi'])}x!", f"prvi u {hm(c['upadi'][0])}, slike u Pictures/Leviatan"
    return "Niko nije dirao", f"cuvao {trajanje(sad - c['od'])}"


def cuvar_provera(c, nea, sad):
    """True kad je ovo nov upad (neko dirao racunar dok zmaj cuva)."""
    if not c["aktivan"] or nea is None or sad - c["od"] < ODLAZAK_S:
        return False
    if nea < 2 and sad - c["zadnji_upad"] >= PAUZA_UPADA:
        c["zadnji_upad"] = sad
        c["upadi"].append(sad)
        return True
    return False


def cuvar_ekran(c):
    if c["upadi"]:
        return f"UPAD {len(c['upadi'])}x!", f"zadnji {hm(c['upadi'][-1])}"
    return "Leviatan cuva", f"od {hm(c['od'])}"


_c = {"aktivan": False}
assert cuvar_kartica(_c, 1000)[0] == "Leviatan cuva"
assert not cuvar_provera(_c, 0.5, 1010)            # jos se odmice od stola
assert not cuvar_provera(_c, 30, 1100)             # niko ne dira
assert cuvar_provera(_c, 0.5, 1101)                # upad
assert not cuvar_provera(_c, 0.5, 1130)            # isti upad, bez nove slike
assert cuvar_provera(_c, 0.5, 1161)                # novi upad posle minut
assert cuvar_kartica(_c, 1200)[0] == "UPAD 2x!" and not _c["aktivan"]
assert cuvar_kartica(_c, 1201) is None and not _c["aktivan"]  # dupli dodir ne ukljucuje ponovo
assert not cuvar_provera(_c, 0.5, 1300)            # iskljucen
cuvar_kartica(_c, 1400)
assert cuvar_kartica(_c, 1400 + 3900) == ("Niko nije dirao", "cuvao 1h 05m")


def uljez():
    """Zakljucaj ekran i uslikaj kamerom (u pozadini, da LCD petlja ne stane)."""
    try:  # GNOME ume da ne odgovori (npr. ekran vec zakljucan/ugasen); slika ide svejedno
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver",
                        "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.Lock"],
                       capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"zakljucavanje nije uspelo: {e}", flush=True)
    os.makedirs(SLIKE, exist_ok=True)
    slika = os.path.join(SLIKE, time.strftime("uljez-%Y-%m-%d_%H-%M-%S.jpg"))
    # 20 kadrova da kamera stigne da podesi svetlo; ostaje poslednji
    subprocess.Popen(["gst-launch-1.0", "-q", "v4l2src", f"device={KAMERA}", "num-buffers=20", "!",
                      "videoconvert", "!", "jpegenc", "!", "multifilesink", f"location={slika}"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return slika


def main():
    jlog, jst = None, {}
    cuvar, za_lcd, osvezeno = {"aktivan": False}, [], 0  # za_lcd: [(kada, gornji, donji)]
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
                    sad = time.time()
                    j = jarvis_novo(jlog, jst) if jlog else None
                    if j:
                        za_lcd.append((sad, *j))
                        print(f"jarvis: {j[0]} -> {j[1]}", flush=True)

                    if cuvar_provera(cuvar, neaktivan_s(), sad):
                        print(f"UPAD: ekran zakljucan, slika {uljez()}", flush=True)
                        osvezeno = 0
                    if cuvar["aktivan"] and sad - osvezeno > 5:  # LCD drzi ekran 8 s; osvezi pre isteka
                        za_lcd.append((sad, *cuvar_ekran(cuvar)))
                        osvezeno = sad

                    for p in [p for p in za_lcd if p[0] <= sad]:
                        za_lcd.remove(p)
                        time.sleep(0.1)  # Uno ima 64 B prijemnog bafera; ne salji sve odjednom
                        s.write(f"J{ascii_lcd(p[1])}\n".encode())
                        time.sleep(0.1)
                        s.write(f"A{ascii_lcd(p[2])}\n".encode())

                    buf += s.read(256)
                    *redovi, buf = buf.split(b"\n")
                    for r in redovi:
                        r = r.decode(errors="replace").strip()
                        print(r, flush=True)
                        if r.partition("UID:")[2].strip() in KLJUC_KARTICE:
                            poruka = cuvar_kartica(cuvar, sad)
                            if poruka:
                                print(f"cuvar: {poruka[0]} / {poruka[1]}", flush=True)
                                za_lcd.append((sad + 3, *poruka))  # posle 3 s zmaja na LCD-u
                                osvezeno = sad + 3
                    time.sleep(1)
        except serial.SerialException as e:  # Uno izvucen ili port zauzet (upload): probaj ponovo
            print(f"port: {e}", file=sys.stderr, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
