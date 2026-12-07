# Leviatan

Mali stoni ekran na Arduino Uno-u. Prinesi RFID karticu i ekran ti kaže koja je vrsta zmaja: svaka kartica uvek dobija istog zmaja. Bela kartica je i ključ za **gost režim**: čist Ubuntu u virtuelnoj mašini preko oba monitora, svaki put nov, iz kog se izlazi samo karticom. Kad ne radiš ništa sa karticama, ekran prikazuje vreme i pesmu koja svira na računaru. Kad pričaš sa Jarvisom (glasovnim asistentom), prikazuje šta je čuo i šta radi.

```
RFID kartica ──13.56 MHz──▶ RC522 ──SPI──▶ Arduino Uno ──▶ LCD 1602
računar (lcd_status.py) ──USB serijski──▶ Arduino Uno
   ├─ vreme
   ├─ pesma (playerctl: Spotify, Brave, ...)
   └─ Jarvis (jarvis.log: šta je čuo / šta radi)
```

## Šta se vidi na ekranu

| Situacija | Gornji red | Donji red | Koliko traje |
|---|---|---|---|
| Kartica prineta | vrsta zmaja (npr. `Leviatan`) | UID kartice (`72 5A E4 20`) | 3 s |
| Gost režim uključen | samo vreme (`21:34`) | prazno, bez tvoje pesme i Jarvisa | dok traje gost režim |
| Izlaz iz gost režima | `Tvoj desktop` | `gost obrisan` | 8 s |
| Jarvis nešto uradi | šta je čuo (`open spotify`) | radnja (`POKRECEM APP: spotify`) ili njegov odgovor | 8 s |
| Ništa se ne dešava | `21:34  > svira` / `21:34  \|\| pauza` | izvođač i naslov (klizi ako je duže od 16 znakova) | stalno |
| Računar ne šalje ništa 5 s | `Vidimo se uskoro` | `choda` | dok se ne javi |

Prednost: kartica > gost režim / Jarvis > vreme i pesma.

## Hardver

| Deo | Napomena |
|---|---|
| Arduino Uno (klon, CH340) | FQBN `arduino:avr:uno`, port `/dev/ttyUSB0` |
| RC522 RFID čitač | samo **13.56 MHz** (MIFARE) kartice, napajanje **3.3V** |
| LCD 1602 (QAPASS, HD44780) | 4-bitni režim |
| Potenciometar 10kΩ | kontrast LCD-a |
| Otpornik 220Ω | pozadinsko svetlo LCD-a |

### Povezivanje: RC522

| RC522 | Uno |
|---|---|
| SDA (SS) | **D10** |
| SCK | **D13** |
| MOSI | **D11** |
| MISO | **D12** |
| RST | **D9** |
| 3.3V | 3.3V |
| GND | **GND pin direktno na Uno-u** (ne preko breadboard šine) |
| IRQ | ne povezuje se |

### Povezivanje: LCD 1602

| LCD pin | Uno |
|---|---|
| 1 VSS | GND |
| 2 VDD | 5V |
| 3 V0 | srednja nožica potenciometra (krajnje nožice na GND i 5V) |
| 4 RS | **D7** |
| 5 RW | **A3** (kod ga drži na LOW) |
| 6 E | **D6** |
| 11 D4 | **D5** |
| 12 D5 | **D4** |
| 13 D6 | **D3** |
| 14 D7 | **D2** |
| 15 A (svetlo +) | **A1** preko otpornika 220Ω (kod ga drži na HIGH) |
| 16 K (svetlo −) | **A2** (kod ga drži na LOW) |

RW, svetlo i masa svetla idu na analogne pinove koje kod drži na HIGH/LOW. Uno nema dovoljno GND/5V pinova, a šine na breadboardu su bile nepouzdane. A0 je slobodan.

## Instalacija

### Arduino

Potrebne biblioteke: `MFRC522` i `LiquidCrystal`.

```bash
arduino-cli lib install MFRC522 LiquidCrystal
arduino-cli compile --upload -p /dev/ttyUSB0 -b arduino:avr:uno rfid_hub
```

Korisnik mora biti u grupi `dialout` da bi pristupio portu (`sudo usermod -aG dialout $USER`, pa se odjavi i prijavi ponovo).

Posle uploada, na serijskom monitoru (9600) treba da piše `RC522 verzija: 0x92` (ili `0x91`). `0x00` ili `0xFF` znači da čitač nije dobro povezan.

### Računar (Linux)

```bash
sudo apt install playerctl python3-serial
python3 lcd_status.py              # podrazumevano /dev/ttyUSB0
python3 lcd_status.py /dev/ttyUSB1 # ili drugi port
```

Skripta svake sekunde šalje vreme i pesmu, a sve što Arduino pošalje (npr. očitane kartice) ispisuje na ekran terminala. Dok skripta radi, drži serijski port, pa je pre uploada novog sketcha treba ugasiti.

#### Automatsko pokretanje

`~/.config/systemd/user/lcd_status.service`:

```ini
[Unit]
Description=Leviatan: vreme, pesma i Jarvis na LCD

[Service]
ExecStart=/usr/bin/python3 -u "%h/putanja/do/leviatan/lcd_status.py"
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now lcd_status.service
```

## Zmajevi

Vrsta se računa iz UID-a kartice, pa ista kartica uvek dobija istog zmaja. Ima ih 16:

Wyvern, Azdaja, Ala, Hidra, Bazilisk, Lindworm, Amfiptera, Kokatris, Drakon, Kuelebre, Lung, Ryu, Tarask, Kecalkoatl, Amfisbena, Leviatan.

Da kartica dobije određenog zmaja, dodaj njen UID i indeks iz liste u `IZABRANE` u [rfid_hub.ino](rfid_hub/rfid_hub.ino):

```cpp
static const byte IZABRANE[][5] = {
  {0x72, 0x5A, 0xE4, 0x20, 15},  // bela kartica -> Leviatan
};
```

## Gost režim

Bela kartica prebacuje računar između **tebe** i **gosta**. Gost je čist Ubuntu u virtuelnoj mašini (QEMU/KVM), preko oba monitora, bez ijednog tvog fajla. Svaki ulazak je **nov desktop**: mašina radi u `-snapshot` režimu, pa se sve što gost uradi briše kad izađe.

- **Ulaz:** prinesi karticu. Oba monitora postanu crna, a za ~5–7 s pojavi se gost. Crno čeka da gost uključi oba ekrana, da se ne vidi QEMU-ov natpis „Display output is not active.“
- **Izlaz:** prinesi karticu ponovo i odmah si na svom desktopu.
- **Hitni izlaz:** **Ctrl+Shift+Delete** na bilo kojoj tastaturi ([hitni_izlaz.py](hitni_izlaz.py) čita tastature direktno iz `/dev/input`, pa radi i dok gost drži tastaturu; Jarvisova virtuelna ydotool tastatura se preskače).
- **Ne može da izađe sam:** prozor je `remote-viewer` u kiosk režimu, sve tvoje GNOME prečice (Super, Ctrl+Alt+T, Alt+Tab...) su isključene dok gost radi ([precice.py](precice.py)), a ako neko ubije prozor, vraća se. U gostu nema Power Off / Restart / Log Out, a i da se ugasi, odmah se podiže nov gost.
- **Pri prijavi:** gost se pali sam (`~/.config/autostart/leviatan-gost.desktop`), ali **samo ako je Uno priključen**. Bez čitača nemaš ključ, pa te ne zaključava.

### Fajlovi

| Fajl | Šta radi |
|---|---|
| [gost](gost) | `gost instaliraj` / `uredi` / `start [--ako-je-uno]` / `stop` / `status` |
| [zavesa.py](zavesa.py) | crni prozori na oba monitora dok se gost ne podigne; `--cekaj` preko QMP-a čeka da gost uključi oba ekrana |
| [hitni_izlaz.py](hitni_izlaz.py) | Ctrl+Shift+Delete → `gost stop` |
| [precice.py](precice.py) | isključi tvoje GNOME prečice dok radi gost, posle ih vrati iste |
| [podesi_gosta.sh](podesi_gosta.sh) | jednom u gostu: drugi ekran od početka pokretanja, bez Power Off/Log Out, bez zaključavanja ekrana |

Sve mašine i podešavanja prikaza su u `~/leviatan-vm/` (osnovna slika `baza.qcow2` ~10 GB, ISO 6 GB). `remote-viewer` dobija svoj config folder `~/leviatan-vm/viewer` (raspored monitora i crna pozadina), pa ne dira tvoje ostale aplikacije.

### Postavljanje od nule

```bash
sudo apt install virt-viewer          # remote-viewer (QEMU i GStreamer su vec na Ubuntu-u)
wget -P ~/leviatan-vm https://releases.ubuntu.com/26.04.1/ubuntu-26.04.1-desktop-amd64.iso
./gost instaliraj                     # iz foldera repoa; kroz instaler: korisnik "gost", bez lozinke pri prijavi
```

Posle instalacije, ugasi gosta pa ga podesi: `./gost uredi`, a u **gostovom** terminalu (proveri da piše `gost@...`):

```bash
wget -qO- 10.0.2.2:8808/p | sudo bash   # sa tvog racunara: python3 -m http.server 8808 --bind 127.0.0.1 u folderu gde je podesi_gosta.sh kao "p"
```

Skripta odbija da radi van virtuelne mašine. Raspored monitora (`monitor-mapping` u `gost`) je podešen za ZOWIE kao monitor 1 (glavni, desno) i DELL kao monitor 2.

### Ako se zaglavi

- Ctrl+Shift+Delete, ili
- Ctrl+Alt+F3, prijavi se svojim nalogom i pokreni `./gost stop` iz foldera repoa, pa Ctrl+Alt+F2 nazad.

## Koja pesma se prikazuje

1. Ako Spotify svira, prikazuje se Spotify.
2. Ako svira bilo šta drugo (npr. video u Brave-u), prikazuje se to.
3. Ako ništa ne svira, prikazuje se ono što je poslednje sviralo. Posle pokretanja skripte, kad to još ne zna, prikazuje Spotify.

Šta piše u donjem redu:

| Odakle svira | Prikaz |
|---|---|
| Spotify (i ostali plejeri) | `Izvođač - Pesma` |
| Browser (Brave, Firefox...), muzika | `Izvođač - Pesma`. Muzika je kad sajt pošalje album (YouTube Music) ili kad je kanal `... - Topic` / `...VEVO`. Ako naslov već sadrži izvođača, ide samo naslov. |
| Browser, video (gaming, obični YouTube) | samo naslov videa |
| Browser, anime sajtovi | samo naslov, bez otpada (`Watch Fullmetal Alchemist Episode 17 in HD Online for Free - Anikoto` → `Fullmetal Alchemist Episode 17`) |

Anime sajtovi (npr. anikoto) ne menjaju naslov stranice kad pređeš na drugu epizodu u istom tabu, pa Brave i dalje javlja staru epizodu. Zato skripta za Brave i naslove sa `Episode N` čita poslednju posećenu adresu tog anime-a iz Brave istorije (`~/.config/BraveSoftware/Brave-Browser/*/History`, samo čitanje) i uzima broj iz `.../ep-26`. Brave novu adresu upiše sa par sekundi zakašnjenja.

LCD nema slova sa kvačicama, pa se tekst pretvara u ASCII: `Đorđe Balašević` postaje `Djordje Balasevic`.

## Jarvis

Skripta prati `~/jarvis/jarvis.log` i iz njega čita šta je Jarvis čuo (`Ti: ...` ili `📱 Telefon: ...`), šta radi (`[POKREĆEM APP]: spotify`) i šta je odgovorio (`AI [...]: ...`). Na ekran ide samo ono na šta je Jarvis stvarno reagovao. Šum iz sobe koji je odbacio ili ignorisao se ne prikazuje. Ako Jarvis nije instaliran, ovaj deo se samo preskače.

## Protokol (računar → Arduino)

Linije teksta na 9600 baud:

| Linija | Značenje |
|---|---|
| `T21:34` | trenutno vreme |
| `P1Izvođač - Pesma` | pesma; `1` svira, `0` pauza, `-` ništa |
| `J<tekst>` | šta je Jarvis čuo, ili gornji red poruke gost režima |
| `A<tekst>` | Jarvisova radnja ili donji red poruke gost režima; pali ovaj ekran na 8 s |

Arduino → računar: `Leviatan UID:72 5A E4 20` za svaku očitanu karticu, i `RC522 izgubljen: 0x..` kad čitač izgubi vezu.

## Ograničenja

- **Samo 13.56 MHz kartice.** Kartice sa odštampanim brojem su obično 125 kHz (EM4100) i RC522 ih ne vidi. Za njih treba RDM6300 čitač.
- **Labave žice obaraju čitač.** Kad se kartica prinese, čitač se pomeri, pa se kontakt na breadboardu prekine i RC522 se resetuje. Kod svake 2 s proverava čitač i sam ga ponovo podesi, ali najbolje je zalepiti ga trakom i koristiti nove, direktne žice.
- **Gost režim nije prava brava.** UID kartice se lako kopira, Ctrl+Shift+Delete zna svako ko ga zna, a Ctrl+Alt+F3 vodi na prijavu (tvoja lozinka i dalje štiti). Izlaz karticom ili prečicom daje tvoj desktop otključan.
- **Prevlačenje prozora između monitora u gostu ne radi** (svaki gostov ekran je poseban prozor). Prozor se prebacuje sa Super+Shift+←/→.
- Gost ima 4 jezgra i 4 GB RAM-a i nema grafičku akceleraciju: za web i video je dovoljno, za igre nije.
- **Spotify kao snap paket** ne da da mu se pročita pesma iz ograničenih (sandbox) procesa. Iz običnog terminala ili kao systemd servis radi normalno.
- Uno ima 64 bajta prijemnog bafera, pa skripta šalje Jarvis linije sa malim razmakom. Duže od 48 znakova se seče.
