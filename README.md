# Leviatan

Mali stoni ekran na Arduino Uno-u. Prinesi RFID karticu i ekran ti kaže koja je vrsta zmaja: svaka kartica uvek dobija istog zmaja. Bela kartica je i ključ za **zmaja čuvara**: kad odeš od računara, zmaj ga čuva, a ko ga dirne dok te nema, dobije zaključan ekran i sliku sa kamere. Kad ne radiš ništa sa karticama, ekran prikazuje vreme i pesmu koja svira na računaru. Kad pričaš sa Jarvisom (glasovnim asistentom), prikazuje šta je čuo i šta radi.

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
| Zmaj čuvar uključen | `Leviatan cuva` (ili `UPAD 2x!`) | `od 23:41` (ili `zadnji 23:52`) | dok ga ne isključiš |
| Zmaj čuvar isključen | `Niko nije dirao` / `UPAD 2x!` | `cuvao 1h 05m` / kada je bio prvi upad | 8 s |
| Jarvis nešto uradi | šta je čuo (`open spotify`) | radnja (`POKRECEM APP: spotify`) ili njegov odgovor | 8 s |
| Ništa se ne dešava | `21:34  > svira` / `21:34  \|\| pauza` | izvođač i naslov (klizi ako je duže od 16 znakova) | stalno |
| Računar ne šalje ništa 5 s | `RFID Hub` | `Spreman!` | dok se ne javi |

Prednost: kartica > zmaj čuvar / Jarvis > vreme i pesma.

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

## Zmaj čuvar

1. Kad odlaziš, prinesi belu karticu. LCD prikaže `Leviatan cuva`.
2. Imaš 15 s da se odmakneš od stola.
3. Ako posle toga neko pomeri miš ili pritisne taster, ekran se odmah zaključa, a kamera ga uslika u `~/Pictures/Leviatan/uljez-<datum>_<vreme>.jpg`. LCD prikazuje `UPAD 1x!`. Nova slika se pravi najranije minut posle prethodne.
4. Kad se vratiš, prvo prinesi karticu, pa tek onda diraj miš. LCD ti kaže da li je neko dirao, koliko puta i kada.

Ključ su kartice iz `KLJUC_KARTICE` u [lcd_status.py](lcd_status.py). Druge kartice samo pokažu zmaja. Potrebni su GNOME (vreme bez miša/tastature i zaključavanje ekrana idu preko njegovog D-Bus-a) i GStreamer za kameru (`gst-launch-1.0`, podrazumevano na Ubuntu-u).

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
| `J<tekst>` | šta je Jarvis čuo, ili gornji red zmaja čuvara |
| `A<tekst>` | Jarvisova radnja ili donji red zmaja čuvara; pali ovaj ekran na 8 s |

Arduino → računar: `Leviatan UID:72 5A E4 20` za svaku očitanu karticu, i `RC522 izgubljen: 0x..` kad čitač izgubi vezu.

## Ograničenja

- **Samo 13.56 MHz kartice.** Kartice sa odštampanim brojem su obično 125 kHz (EM4100) i RC522 ih ne vidi. Za njih treba RDM6300 čitač.
- **Labave žice obaraju čitač.** Kad se kartica prinese, čitač se pomeri, pa se kontakt na breadboardu prekine i RC522 se resetuje. Kod svake 2 s proverava čitač i sam ga ponovo podesi, ali najbolje je zalepiti ga trakom i koristiti nove, direktne žice.
- **Zmaj čuvar nije prava brava.** UID kartice se lako kopira, a ko zna da isključi skriptu ili izvuče Uno, isključio je i čuvara. Služi da znaš da je neko čačkao, ne da ga zaustavi; ekran je i dalje zaključan tvojom lozinkom.
- **Spotify kao snap paket** ne da da mu se pročita pesma iz ograničenih (sandbox) procesa. Iz običnog terminala ili kao systemd servis radi normalno.
- Uno ima 64 bajta prijemnog bafera, pa skripta šalje Jarvis linije sa malim razmakom. Duže od 48 znakova se seče.
