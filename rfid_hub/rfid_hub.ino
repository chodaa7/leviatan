// RFID Hub: Uno + RC522 + LCD 1602. Kartica -> vrsta zmaja i UID; inace vreme i pesma sa racunara.
#include <SPI.h>
#include <MFRC522.h>
#include <LiquidCrystal.h>

MFRC522 rfid(10, 9);                    // SDA=D10, RST=D9
LiquidCrystal lcd(7, 6, 5, 4, 3, 2);    // RS, E, D4, D5, D6, D7

void spreman() {
  lcd.clear();
  lcd.print("Vidimo se uskoro");
  lcd.setCursor(0, 1);
  lcd.print("     choda");
}

void setup() {
  Serial.begin(9600);
  pinMode(A0, OUTPUT);                  // slobodan (ranije V0); kontrast je sad na potenciometru
  digitalWrite(A0, LOW);
  pinMode(A1, OUTPUT); digitalWrite(A1, HIGH);  // pozadinsko svetlo: A1 -> 220R -> LCD A (pin 15)
  pinMode(A2, OUTPUT); digitalWrite(A2, LOW);   // LCD K (pin 16) -> A2 = GND
  pinMode(A3, OUTPUT); digitalWrite(A3, LOW);   // LCD RW (pin 5) -> A3 = GND (sine breadboarda nepouzdane)
  lcd.begin(16, 2);
  SPI.begin();
  rfid.PCD_Init();
  spreman();
  byte v = rfid.PCD_ReadRegister(rfid.VersionReg);
  Serial.print("RC522 verzija: 0x"); Serial.println(v, HEX);  // 0x00/0xFF = citac nije povezan
}

// Vrste zmajeva; ista kartica (UID) uvek dobija istu vrstu. LCD nema c/s/z sa kvacicom.
const char* const ZMAJEVI[] = {
  "Wyvern", "Azdaja", "Ala", "Hidra", "Bazilisk", "Lindworm", "Amfiptera", "Kokatris",
  "Drakon", "Kuelebre", "Lung", "Ryu", "Tarask", "Kecalkoatl", "Amfisbena", "Leviatan"
};
const byte BROJ_ZMAJEVA = sizeof(ZMAJEVI) / sizeof(ZMAJEVI[0]);

byte vrstaZaUid() {
  // Rucno izabrane kartice: {UID, indeks u ZMAJEVI}. Ostale dobijaju vrstu iz hash-a.
  static const byte IZABRANE[][5] = {
    {0x72, 0x5A, 0xE4, 0x20, 15},  // bela kartica -> Leviatan
  };
  for (byte k = 0; k < sizeof(IZABRANE) / sizeof(IZABRANE[0]); k++)
    if (rfid.uid.size == 4 && memcmp(rfid.uid.uidByte, IZABRANE[k], 4) == 0) return IZABRANE[k][4];
  byte h = 0;
  for (byte i = 0; i < rfid.uid.size; i++) h = h * 31 + rfid.uid.uidByte[i];
  return h % BROJ_ZMAJEVA;
}

// Status sa racunara (skripta lcd_status): "T21:34" = vreme, "P1Izvodjac - Pesma" (1 svira,
// 0 pauza, - nista). Bez poruka 5 s -> ekran "Spreman!".
char vreme[6] = "";
char pesma[49] = "";
char stanje = '-';
unsigned long zadnjiStatus = 0, karticaDo = 0, zadnjeCrtanje = 0;
byte pomeraj = 0;
// Jarvis: "J<sta je cuo>" pa "A<radnja>" -> 8 s ekran: gore cuo, dole radnja
char jCuo[49] = "", jRadnja[49] = "";
unsigned long jarvisDo = 0;
unsigned int jPomeraj = 0;

void citajSerijski() {
  static char red[56];
  static byte n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') { if (n < sizeof(red) - 1) red[n++] = c; continue; }
    red[n] = 0;
    if (red[0] == 'T') { strncpy(vreme, red + 1, 5); vreme[5] = 0; zadnjiStatus = millis(); }
    if (red[0] == 'P' && n >= 2) {
      stanje = red[1];
      if (strncmp(pesma, red + 2, sizeof(pesma) - 1) != 0) pomeraj = 0;
      strncpy(pesma, red + 2, sizeof(pesma) - 1); pesma[sizeof(pesma) - 1] = 0;
      zadnjiStatus = millis();
    }
    if (red[0] == 'J') { strncpy(jCuo, red + 1, sizeof(jCuo) - 1); jCuo[sizeof(jCuo) - 1] = 0; }
    if (red[0] == 'A') {
      strncpy(jRadnja, red + 1, sizeof(jRadnja) - 1); jRadnja[sizeof(jRadnja) - 1] = 0;
      jarvisDo = millis() + 8000; jPomeraj = 0;
    }
    n = 0;
  }
}

void pisiRed(byte r, const char* tekst, unsigned int od) {  // tacno 16 znakova, bez lcd.clear() da ne treperi
  lcd.setCursor(0, r);
  byte len = strlen(tekst);
  for (byte i = 0; i < 16; i++) {
    if (len <= 16) lcd.print(i < len ? tekst[i] : ' ');
    else { byte j = (od + i) % (len + 3); lcd.print(j < len ? tekst[j] : ' '); }  // klizi u krug
  }
}

void crtajStatus() {
  if (jarvisDo && (long)(millis() - jarvisDo) < 0) {  // oba reda klize nezavisno (modulo svoje duzine)
    pisiRed(0, jCuo, jPomeraj); pisiRed(1, jRadnja, jPomeraj); jPomeraj++;
    return;
  }
  jarvisDo = 0;
  if (millis() - zadnjiStatus > 5000) { pisiRed(0, "Vidimo se uskoro", 0); pisiRed(1, "     choda", 0); return; }
  char gore[17];
  const char* s = stanje == '1' ? "  > svira" : stanje == '0' ? "  || pauza" : "";
  snprintf(gore, sizeof(gore), "%s%s", vreme, s);
  pisiRed(0, gore, 0);
  pisiRed(1, stanje == '-' ? "" : pesma, pomeraj);
  if (strlen(pesma) > 16) pomeraj = (pomeraj + 1) % (strlen(pesma) + 3);
}

void loop() {
  citajSerijski();
  if (karticaDo && millis() > karticaDo) karticaDo = 0;
  if (!karticaDo && millis() - zadnjeCrtanje > 400) { zadnjeCrtanje = millis(); crtajStatus(); }

  // Labav kontakt resetuje RC522; svake 2 s proveri da li je ziv i ponovo ga podesi.
  static unsigned long zadnjaProvera = 0;
  if (millis() - zadnjaProvera > 2000) {
    zadnjaProvera = millis();
    byte v = rfid.PCD_ReadRegister(rfid.VersionReg);
    if (v != 0x91 && v != 0x92) {
      Serial.print("RC522 izgubljen: 0x"); Serial.println(v, HEX);
      rfid.PCD_Init();
    } else if (!(rfid.PCD_ReadRegister(rfid.TxControlReg) & 0x03)) {
      Serial.println("RC522 antena bila ugasena, palim");
      rfid.PCD_Init();
    }
  }
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) return;
  const char* ime = ZMAJEVI[vrstaZaUid()];
  lcd.clear();
  lcd.print(ime);
  lcd.setCursor(0, 1);
  Serial.print(ime);
  Serial.print(" UID:");
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) { lcd.print('0'); Serial.print('0'); }
    lcd.print(rfid.uid.uidByte[i], HEX);
    Serial.print(rfid.uid.uidByte[i], HEX);
    if (i + 1 < rfid.uid.size) { lcd.print(' '); Serial.print(' '); }
  }
  Serial.println();
  rfid.PICC_HaltA();
  karticaDo = millis() + 3000;  // zmaj ostaje 3 s, pa se vraca vreme/pesma
}
