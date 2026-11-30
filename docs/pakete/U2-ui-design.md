# U2 Überarbeitung der Browser-Oberfläche (Nutzerauftrag 30.11.2026, E-108)

Ziel: intuitiv bedienbar, möglichst wenige unnötige Klicks, Stil zunächst nach Apples Designprinzipien (Human Interface
Guidelines: Klarheit, Zurückhaltung/„Deference“, Tiefe und klare Hierarchie). Klasse: **normal (UI)** → Tests + Manager-Diff;
Buchungs-/Spielzustandslogik bleibt unverändert (sonst kritisch). Keine Build-Kette, keine neue Abhängigkeit, keine Webfonts
aus dem Netz (offline).

## U2a Visueller Stil (zuerst)
- Gestaltungstokens in `app.css` (`:root`): Systemschrift-Stapel (`-apple-system, BlinkMacSystemFont, "SF Pro Text",
  "Segoe UI Variable", "Segoe UI", system-ui, sans-serif`), Typo-Skala mit klarer Hierarchie (großer Titel, Überschrift, Text,
  Fußnote), 8-pt-Raster für Abstände, Radien 10–14 px (Karten/Sheets), dezente Schatten/Materialtiefe statt Rahmen.
- Farben: ruhige, dunkle Grundfläche (TV) mit hellem Modus über `prefers-color-scheme`; **eine** Akzentfarbe (System-Blau-ähnlich)
  für Primäraktionen, Signalfarben nur für Status (Grün ok, Orange Warnung, Rot Fehler/Bust); Kontrast ≥ WCAG AA.
- Komponenten: gefüllte Primärknöpfe, getönte Sekundärknöpfe, Segment-Steuerelemente statt Auswahllisten wo ≤ 4 Optionen,
  Listen in gruppierten, abgerundeten Abschnitten („inset grouped“), Dialoge als Sheets, klare Fokus-Ringe (Tastatur/TV).
- Spielansicht: aktiver Spieler und Rest dominant; Nebeninformationen (Diagnose, Kameras, Kalibrierung) zurückgenommen.
- Bestehende IDs, Rollen, Texte, die Tests prüfen, und das Layout ohne Scrollen (1280×720, 4 Spieler, Mobil) bleiben erhalten.
- Ergebnis zusätzlich: Liste konkreter Klickpfad-Vereinfachungen (Ist-Klicks → Soll-Klicks) als Grundlage für U2b.

## U2b Weniger Klicks (danach, Manager wählt aus der U2a-Liste)
Kandidaten: Schnellstart „Wie zuletzt“ prominent als erste Aktion; Standardwerte vorbelegt; seltene Einstellungen in ein
Sheet; Korrekturen direkt am Dart (ein Tipp) statt über Menüs; Bestätigungen nur bei destruktiven Aktionen.

## Abnahme
- Alle bestehenden Node- und Edge-Browsertests grün (ggf. nur Selektoranpassungen ohne Abschwächung).
- Screenshots (Edge headless) Start, Spiel 2/4 Spieler, Dialog, Mobil, hell/dunkel unter `.local/u2/` zum Manager-Vergleich.
- Zwischenberichte nutzen dieselben Tokens (gleiches Erscheinungsbild).
