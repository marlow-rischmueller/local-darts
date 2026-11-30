# U3 Produktreife der Oberfläche (Nutzer-Rückmeldung 30.11.2026, E-112)

Rückmeldung: Design als Anfang okay, wirkt aber wie Beta/Testversion; Übersichtsseite fehlt; Kalibrierwerte unverständlich;
Beenden-Knopf fehlt; Spielseite wirkt wie Testversion. Klasse **normal (UI)**; Server-Beenden **normal+** (Test + Manager-Diff).
Spiel-/Buchungslogik unverändert, bestehende Funktionen bleiben erreichbar.

## U3a Übersichtsseite und Beenden
- Neue Startansicht „Übersicht“ (Landing): großer Primärbereich *Spielen* (Wie zuletzt / Neues Spiel / Fortsetzen, falls laufend),
  Kacheln *Spielmodi* (aus `/api/modes`, sobald F3.10a da ist), *Profile*, *Statistik & Verlauf*, *System* (Kameras, Kalibrierung,
  Sicherungen – je mit Ampelstatus in Klartext), *Einstellungen* (Regeln, Anzeige). „Neues Spiel“ öffnet die bisherige Startmaske.
- Knopf **Beenden** (Übersicht und Kopfzeile-Menü): Sheet „LocalDarts beenden? Laufendes Spiel bleibt gespeichert“ → `POST /api/shutdown`
  (gleiches Schutzmuster wie andere schreibende APIs), Server fährt Worker und sich selbst sauber herunter (bestehender T5-Pfad),
  Seite zeigt „LocalDarts wurde beendet. Fenster kann geschlossen werden.“
## U3b Spielseite wie fertige Software
- Normalmodus zeigt nur Spielrelevantes: Spieler/Rest, Besuch, Board, Eingabe, primäre Aktion, *Pause*, *Menü* (Abbrechen, Bericht,
  Einstellungen). Diagnose, Kameras, Kalibrierung, Testmodus/Bestätigung und „Test beenden“ wandern in einen **Service-Bereich**
  (Menü → Service, oder automatisch sichtbar, wenn der Testmodus aktiv ist).
- Statuszeile in Klartext statt Technik („Aufnahme 1 · vorläufig …“ → z. B. „Dart 2 bitte werfen“ / „Board leer? Bitte Darts ziehen“);
  Fachdetails per Antippen. Status-Chips („Automatik gesperrt“) nur bei Handlungsbedarf, mit kurzer Handlungsanweisung.
- Feinschliff: einheitliche Abstände/Höhen, keine Unterstreichungs-Links als Knöpfe, ruhige Übergänge (respektiert „Bewegung reduzieren“),
  leere Zustände mit Text, Icons (inline SVG, eigene einfache Formen, keine Fremd-Iconsets).
## U3c Kalibrierung verständlich
- Ampel + ein Satz Klartext („Kalibrierung gut – Abweichung ca. 0,6 mm“). Darunter aufklappbar „Was bedeuten die Werte?“:
  RMS Fit (mittlere Abweichung der Boardpunkte zum berechneten Modell auf den Kalibrierbildern), RMS Kreuzvalidierung (dieselbe Abweichung
  auf zurückgehaltenen Punkten – zeigt, ob das Modell verallgemeinert), RMS Bild (Abweichung in Pixeln im Kamerabild), je mit Grenzwerten
  aus E-104 (≤ 1,5 mm / ≤ 1,8 mm, typisch 0,55–0,68 mm) und was zu tun ist, wenn rot.
## Abnahme
Tests für Übersicht, Shutdown (API-Schutz, sauberes Ende, laufendes Spiel bleibt), Service-Bereich, Klartext-Status (Node-Logik);
alle Node- und Edge-Dateien seriell grün; Screenshots `.local/u3/` hell/dunkel, TV/Mobil.
