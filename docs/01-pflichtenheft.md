# Pflichtenheft – Local Darts

**Version:** 1.0 (Planungsbaseline) · **Datum:** 18.10.2026 · **Status:** Zur technischen Validierung; keine Implementierungsabnahme.

## 1. Zweck und Abgrenzung
Entwicklung einer eigenständigen Steel-Darts-Scoring-Anwendung für ein physisches Winmau Blade 6. Drei USB-Kameras erkennen eingesteckte Darts über **klassische Bildverarbeitung**. Die Software bucht Treffer automatisch, verwaltet 501-Spiele, ist lokal/offline nutzbar und über TV/PC sowie Mobilbrowser vollständig bedienbar. Bestehende öffentliche Git-Repositories sind zuerst als Baseline zu untersuchen.

**Nicht MVP:** ML-basierte Erkennung, weitere Spielmodi als 501, historische Ghost-Gegner-Oberfläche, umfangreiche Analysen, mehrere Designs, Cloud-/Online-Multiplayer. **Technische Vorsorge** für spätere Funktionen ist ausdrücklich erwünscht.

## 2. Einsatzumgebung
- Dartboard: Winmau Blade 6; Winmau Plasma Ice (weißes Ringlicht); weißer Winmau Pro-Line-Surround; drei weiße König Design Kamerahalter.
- Kameras: 3 × OV9732 USB, nominell 720p, 30 fps, 100°; USB-Hub und aktive USB-3.2-Verlängerung (5 m). Strombedarf, Hub-Topologie, simultane FPS und Stabilität sind zu messen.
- Rechner: Dell OptiPlex 3090 SFF, Intel Core i3-10100, 16 GB RAM, 256 GB SSD, Windows 11 Pro; Betrieb im offenen IKEA-KALLAX-Fach (Wärmeentwicklung prüfen).
- Netzwerk: lokales Heimnetz/WLAN über TP-Link Archer T3U; keine Internetabhängigkeit im Betrieb.
- Anzeige: Samsung UE55KU6409U 55" 4K TV, Hoch- oder Querformat, auch Teilfenster; Videoanschluss/Adapter und Ausrichtung vor Ort prüfen.
- Eingabe: Mobilbrowser, iPad, PC-Browser, Maus/Tastatur; gleichberechtigt.
- Entwicklung: separater Windows-PC; Git-basierte Übertragung freigegebener Builds auf Dell.

## 3. Funktionale Anforderungen

| ID | Priorität | Anforderung | Prüfkriterium |
|---|---|---|---|
| F-01 | MUSS | Drei Kameras parallel erfassen und diagnostizieren | Alle drei Streams gleichzeitig sichtbar; FPS, Auflösung, Aussetzer und Fehler protokollierbar |
| F-02 | MUSS | Treffer ausschließlich mit klassischer Bildverarbeitung bestimmen | Vision-Pipeline enthält kein verpflichtendes ML-Modell; Verfahren dokumentiert |
| F-03 | MUSS | Möglichst automatische Kalibrierung, optional manuelle Fixpunkte | Geführter Kalibrierablauf; gespeicherte Daten nach Neustart nutzbar; manuelle Korrektur möglich |
| F-04 | MUSS | Kameras automatisch zuordnen, manuell übersteuerbar | Zuordnung nach Neustart geprüft; Vorschau/Neuzuordnung vorhanden |
| F-05 | SOLL | Zahlenring/Segmentgeometrie für Orientierung nutzen | Machbarkeit gegen Testbilder geprüft und Ergebnis dokumentiert |
| F-06 | MUSS | Mehrkamera-Fusion und Behandlung verdeckter Spitzen | Kandidaten/Unsicherheiten werden nachvollziehbar verarbeitet; kein frei erfundener Treffer |
| F-07 | MUSS | Erkannte Treffer ohne routinemäßige Bestätigung buchen | Normaler Treffer erscheint automatisch im Spielstand |
| F-08 | MUSS | Unsichere/nicht erkannte Würfe beherrschbar machen | Klarer, unaufdringlicher Fehlerzustand; manuelle Erfassung möglich; keine stille Falschbuchung |
| F-09 | MUSS | Board-Leer-Erkennung/Turn-Ende untersuchen und implementieren | Kein Doppelzählen beim Herausziehen; Spielerwechsel nach definiertem Ablauf |
| F-10 | MUSS | Optional Diagnoseframes speichern | Pro Ereignis relevante Kamerabilder speicherbar; Begrenzung/Löschung konfigurierbar |
| F-11 | MUSS | 501 mit Straight/Double/Master In und Straight/Double/Master Out | Kombinationen korrekt auswählbar; automatisierte Regeltests vorhanden |
| F-12 | MUSS | 1–4 Spieler; Solo-Modus; lokale Profile und Teams | Solo und 2–4 Spieler sowie Teamkonfiguration benutzbar; konkrete Teamregeln im Detailentwurf spezifizieren |
| F-13 | MUSS | Standard 1 Leg; Best of X Legs und Sets | Konfiguration und Siegerermittlung getestet; ungerade X bei Best-of sinnvoll validieren |
| F-14 | MUSS | Automatischer Spielerwechsel mit manueller Übersteuerung | Nach 3 Darts/Checkout und Board-Leer-Zustand korrekt; manuelle Aktion vorhanden |
| F-15 | MUSS | Jeden Dart des aktuellen Durchgangs einzeln korrigieren | Dart 1/2/3 auch nach weiteren Darts änderbar, solange Darts im Board; Bust/Checkout/Stats neu berechnet |
| F-16 | MUSS | Korrektur über virtuelles Board und Segment/Multiplikator | Beide Eingabewege auf Mobilgerät und PC nutzbar |
| F-17 | MUSS | Basisstatistiken und Checkout-Vorschläge | Restpunkte, letzte Darts, 3-Dart-Average, Legs/Sets, Checkout-Hilfe angezeigt; Regeln berücksichtigt |
| F-18 | MUSS | Responsive Weboberfläche, dunkles minimalistisches Theme | Hochformat, Querformat, geteiltes Fenster und Mobilansicht funktional getestet |
| F-19 | MUSS | Sämtliche Funktionen am TV/PC und Mobilgerät bedienbar | Kein exklusiv mobiles oder exklusiv PC-gebundenes Konfigurationsfeature |
| F-20 | MUSS | Schnellstart mit letzter Konfiguration | Wiederholtes Spiel mit wenigen Aktionen startbar |
| F-21 | MUSS | Automatischer Systemstart | Dienste und Browseroberfläche nach Windows-Login/Start verfügbar; Autostart-Verfahren dokumentiert |
| F-22 | MUSS | Wiederherstellung nach Absturz/Neustart | Letzter konsistenter Spielstand wird rekonstruiert; unklarer physischer Boardzustand wird abgefragt |
| F-23 | MUSS | Kameraausfall behandeln | Status, Wiederverbindungsversuch und manuelle Punkteeingabe ohne Datenverlust |
| F-24 | MUSS | Lokale Fernwartung | SSH, RDP und lokale Tastatur/Maus; nur Heimnetz, keine öffentliche Portfreigabe |
| F-25 | MUSS | Kontrollierte Updates und Rollback | Freigegebenes Release installieren, vorherige Version wiederherstellbar; Datenmigration berücksichtigt |
| F-26 | MUSS | Vollständig offline spielbar | Start, Erkennung, Spiel und Korrektur ohne Internetzugang möglich |
| F-27 | MUSS | Einzelne Dart-Ereignisse dauerhaft speichern | Eventdaten erlauben später historische Legs/Ghost-Gegner; keine vollständige UI dafür im MVP |

**Hinweis zu F-12:** Teams sind ausdrücklich MVP; genaue Teamvarianten (z. B. Doppel/Wechselregeln) müssen vor Implementierung des Teammodus spezifiziert und abgenommen werden. Keine stillschweigende Annahme.

## 4. Nichtfunktionale Anforderungen
- **Usability:** Spielablauf mit möglichst wenigen Interaktionen; keine Bestätigung jedes regulären Wurfs. Fehlerkorrektur schnell und eindeutig.
- **Qualität:** Messbare Erkennung anhand eigener gelabelter Kameradatensätze; zunächst Baseline erheben, dann verbindliche Zielschwellen vereinbaren. Keine unbelegte Genauigkeitszusage.
- **Leistung:** Ausgewogenheit zwischen Genauigkeit und Reaktionszeit; tatsächliche Latenz auf i3-10100 messen. Kein vorab garantierter Grenzwert.
- **Robustheit:** Wiederverbindung von USB-Kameras, Persistenz und idempotente Eventverarbeitung; absturzsichere Wiederherstellung.
- **Datenschutz:** Daten lokal, keine Cloud-Pflicht; optionale Diagnosedaten begrenzen und löschen können.
- **Wartbarkeit:** Modulgrenzen, dokumentierte APIs, reproduzierbare Installation, Versions-/Lizenznachweise.
- **Sicherheit:** Lokale Bindung/Firewall, Authentisierung für administrative Aktionen und Fernwartung; auch Heimnetz ist keine pauschale Vertrauensgrenze.
- **Kompatibilität:** Windows 11 Pro als Ziel; Weboberfläche browserübergreifend und größenadaptiv.

## 5. Spielregel-Spezifikation (präzisierungsbedürftige Randfälle)
- 501 als Startpunkt je Leg; In-Regel bestimmt, ab wann Punkte zählen; Out-Regel bestimmt gültigen Abschluss.
- **Master In/Out** bedeutet Double oder Triple; Bull-Regeln (25/50) gemäß gewähltem Darts-Regelwerk explizit festlegen und testen.
- Bust, Überschreiten der Restpunkte, unerreichbare Restwerte bei Double/Master Out, Abschluss in Dart 1/2/3, Spielerwechsel und nachträgliche Korrektur als separate Testfälle.
- Checkout-Vorschläge müssen aktive Out-Regel berücksichtigen; kein Vorschlag für regelwidrigen Abschluss.
- Solo-Spiel und Best-of-Konfigurationen müssen konsistente Sieg-/Abbruchbedingungen haben.
- Teams: genaue Zuordnung Spieler→Team, Zugreihenfolge, gemeinsame/getrennte Punktestände und Statistikaggregation sind vor Umsetzung zu klären.

## 6. Abnahmestrategie
MVP gilt erst als abgenommen, wenn die Muss-Anforderungen auf dem Ziel-PC mit realer Hardware nachweisbar erfüllt sind, die in `docs/05-testkonzept.md` vereinbarten Messschwellen erreicht werden und kritische Wiederherstellungs-/Korrekturtests bestehen. Teilfunktionen dürfen früher als Meilensteine abgenommen werden. Offene Unsicherheiten sind im Risikoregister zu führen.

## 7. Erweiterungen
Siehe `planning/erweiterungsregister.md`. Architektur soll Einzelwurf-Ereignisse, reproduzierbare Legs, austauschbare Spielmodi, Teams, Themes und Statistikauswertung ermöglichen, ohne diese Funktionen vorzeitig vollständig umzusetzen.
