# Pflichtenheft – Local Darts

**Version:** 1.2 · **Datum:** 18.10.2026 · **Status:** Zur technischen Validierung; keine Implementierungsabnahme.

**Änderungshistorie:** v1.0 Planungsbaseline · v1.1 (18.10.2026) **bewusste Präzisierung** der zulässigen Erkennungsverfahren: kompakte lokale ML-Modelle sind zulässig (Abschnitt 1a, F-02; Entscheidung in `docs/adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`) · v1.2 (18.10.2026, M0-Review) Korrektur der Entwicklungsumgebung (§2, Entscheidung D-5), konsistente Formulierung automatische Buchung vs. Unsicherheit (F-07/F-08), ausdrückliche Liste offener Teamregeln (§5).

## 1. Zweck und Abgrenzung
Entwicklung einer eigenständigen Steel-Darts-Scoring-Anwendung für ein physisches Winmau Blade 6. Drei USB-Kameras erkennen eingesteckte Darts über **lokal ausgeführte Bildverarbeitung** – klassisch, geometrisch, mit kompakten ML-Modellen oder hybrid (siehe Abschnitt 1a). Die Software bucht Treffer automatisch, verwaltet 501-Spiele, ist lokal/offline nutzbar und über TV/PC sowie Mobilbrowser vollständig bedienbar. Bestehende öffentliche Git-Repositories sind zuerst als Baseline zu untersuchen.

**Nicht MVP:** weitere Spielmodi als 501, historische Ghost-Gegner-Oberfläche, umfangreiche Analysen, mehrere Designs, Cloud-/Online-Multiplayer. **Technische Vorsorge** für spätere Funktionen ist ausdrücklich erwünscht.

## 1a. Zulässige Erkennungsverfahren *(bewusste Präzisierung v1.1, 18.10.2026)*
Die frühere Formulierung „ausschließlich klassische Bildverarbeitung, kein ML“ beruhte auf einem Missverständnis und ist ersetzt.

- **Zulässig und gleichberechtigt:** klassische OpenCV-Bildverarbeitung, geometrische Verfahren, effiziente ML-/Deep-Learning-Modelle (z. B. YOLO) mit lokaler Inferenz über ONNX Runtime oder OpenVINO sowie hybride Kombinationen.
- **Ausgeschlossen:** cloudbasierte KI-Dienste; große generative KI- oder Vision-Language-Modelle; zwingende Abhängigkeit von dedizierten GPUs/TPUs; unnötig komplexe oder ressourcenintensive Lösungen.
- **Randbedingung:** vollständig offline lauffähig auf Intel Core i3-10100, 16 GB RAM, Windows 11 Pro, ohne dedizierte GPU.
- **Bewertungsreihenfolge:** 1. Erkennungsgenauigkeit · 2. Zuverlässigkeit · 3. ausreichende Geschwindigkeit auf der CPU · 4. möglichst automatische Kalibrierung · 5. Multi-Kamera-Fähigkeit · 6. Wartbarkeit/Wiederverwendbarkeit · 7. vollständige Offline-Funktionalität.
- **Nachweise bei ML:** Herkunft und Lizenz der Gewichte, Inferenz-Backend, gemessene CPU-Latenz, Abhängigkeiten und Installationsaufwand.

## 2. Einsatzumgebung
- Dartboard: Winmau Blade 6; Winmau Plasma Ice (weißes Ringlicht); weißer Winmau Pro-Line-Surround; drei weiße König Design Kamerahalter.
- Kameras: 3 × OV9732 USB, nominell 720p, 30 fps, 100°; USB-Hub und aktive USB-3.2-Verlängerung (5 m). Strombedarf, Hub-Topologie, simultane FPS und Stabilität sind zu messen.
- Rechner: Dell OptiPlex 3090 SFF, Intel Core i3-10100, 16 GB RAM, 256 GB SSD, Windows 11 Pro; Betrieb im offenen IKEA-KALLAX-Fach (Wärmeentwicklung prüfen).
- Netzwerk: lokales Heimnetz/WLAN über TP-Link Archer T3U; keine Internetabhängigkeit im Betrieb.
- Anzeige: Samsung UE55KU6409U 55" 4K TV, Hoch- oder Querformat, auch Teilfenster; Videoanschluss/Adapter und Ausrichtung vor Ort prüfen.
- Eingabe: Mobilbrowser, iPad, PC-Browser, Maus/Tastatur; gleichberechtigt.
- Entwicklung *(korrigiert v1.2, D-5)*: aktuell MacBook mit macOS, später zusätzlich ein Windows-11-Haupt-PC (**nicht** identisch mit dem Dell; präzisiert 18.10.2026, D-9, `docs/07-umgebungen.md`); Wechsel zwischen beiden Rechnern über ein gemeinsames Git-Repository. Produktives Zielsystem ist der Dell (oben); die drei OV9732-Kameras werden am Zielsystem getestet. Plattformunabhängige Komponenten sollen auf macOS und Windows entwickel- und testbar sein; Windows-spezifische Hardwaretests finden auf Windows statt. Erfolgreiche macOS-Tests gelten **nicht** als Nachweis der Windows-Kompatibilität. Keine fest codierten betriebssystemspezifischen Pfade. Freigegebene Builds gelangen Git-basiert auf den Dell.

## 3. Funktionale Anforderungen

| ID | Priorität | Anforderung | Prüfkriterium |
|---|---|---|---|
| F-01 | MUSS | Drei Kameras parallel erfassen und diagnostizieren | Alle drei Streams gleichzeitig sichtbar; FPS, Auflösung, Aussetzer und Fehler protokollierbar |
| F-02 | MUSS | Treffer lokal auf der Ziel-CPU bestimmen – klassisch, geometrisch, kompaktes ML oder hybrid *(präzisiert v1.1)* | Läuft offline auf i3-10100 ohne dedizierte GPU; keine Cloud-, generativen oder VLM-Modelle; Verfahren, Modellherkunft, Gewichtslizenz und gemessene CPU-Latenz dokumentiert |
| F-03 | MUSS | Möglichst automatische Kalibrierung, optional manuelle Fixpunkte | Geführter Kalibrierablauf; gespeicherte Daten nach Neustart nutzbar; manuelle Korrektur möglich |
| F-04 | MUSS | Kameras automatisch zuordnen, manuell übersteuerbar | Zuordnung nach Neustart geprüft; Vorschau/Neuzuordnung vorhanden |
| F-05 | SOLL | Zahlenring/Segmentgeometrie für Orientierung nutzen | Machbarkeit gegen Testbilder geprüft und Ergebnis dokumentiert |
| F-06 | MUSS | Mehrkamera-Fusion und Behandlung verdeckter Spitzen | Kandidaten/Unsicherheiten werden nachvollziehbar verarbeitet; kein frei erfundener Treffer |
| F-07 | MUSS | Treffer bei **hinreichend zuverlässiger** Erkennung automatisch und ohne Bestätigungsdialog buchen *(präzisiert v1.2)* | Zuverlässig erkannter Treffer erscheint automatisch im Spielstand; das Zuverlässigkeitskriterium (Buchungspolitik) wird nach Messungen festgelegt (O-18) und ist dokumentiert |
| F-08 | MUSS | Unsichere, widersprüchliche oder nicht erkannte Würfe weder stillschweigend buchen noch erfinden *(präzisiert v1.2)* | Erkannte Position ist in Score und virtuellem Board sichtbar; einfache manuelle Korrektur bzw. Erfassung möglich; nicht erkannte Würfe und Sperren werden klar gemeldet; keine stille Falschbuchung. Interne Qualitätskennzeichnung nur für Auswertung/Service, nicht im Spiel *(präzisiert E-135, 02.12.2026)* |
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
- **Leistung:** Ausgewogenheit zwischen Genauigkeit und Reaktionszeit; tatsächliche Latenz auf i3-10100 messen, bei ML-Komponenten einschließlich Inferenzzeit und CPU-Last. Kein vorab garantierter Grenzwert.
- **Robustheit:** Wiederverbindung von USB-Kameras, Persistenz und idempotente Eventverarbeitung; absturzsichere Wiederherstellung.
- **Datenschutz:** Daten lokal, keine Cloud-Pflicht; optionale Diagnosedaten begrenzen und löschen können.
- **Wartbarkeit:** Modulgrenzen, dokumentierte APIs, reproduzierbare Installation, Versions-/Lizenznachweise (bei ML auch für Modellgewichte und, soweit bekannt, Trainingsdaten).
- **Sicherheit:** Lokale Bindung/Firewall, Authentisierung für administrative Aktionen und Fernwartung; auch Heimnetz ist keine pauschale Vertrauensgrenze.
- **Kompatibilität:** Windows 11 Pro als Ziel; Weboberfläche browserübergreifend und größenadaptiv.

## 5. Spielregel-Spezifikation (präzisierungsbedürftige Randfälle)
- 501 als Startpunkt je Leg; In-Regel bestimmt, ab wann Punkte zählen; Out-Regel bestimmt gültigen Abschluss.
- **Master In/Out** bedeutet Double oder Triple; Bull-Regeln (25/50) gemäß gewähltem Darts-Regelwerk explizit festlegen und testen.
- Bust, Überschreiten der Restpunkte, unerreichbare Restwerte bei Double/Master Out, Abschluss in Dart 1/2/3, Spielerwechsel und nachträgliche Korrektur als separate Testfälle.
- Checkout-Vorschläge müssen aktive Out-Regel berücksichtigen; kein Vorschlag für regelwidrigen Abschluss.
- Solo-Spiel und Best-of-Konfigurationen müssen konsistente Sieg-/Abbruchbedingungen haben.
- Teams: genaue Zuordnung Spieler→Team, Zugreihenfolge, gemeinsame/getrennte Punktestände und Statistikaggregation sind vor Umsetzung zu klären.
- **Offene Teamregeln (O-07, ausdrücklich nicht festgelegt)** *(ergänzt v1.2)*: Spielerprofile, Teams und Basisstatistiken gehören zum MVP; folgende Regeln sind vor der Implementierung des Teammodus zu entscheiden:
  1. Teamgröße(n) und Anzahl Teams je Match.
  2. Gemeinsamer Team-Restwert oder getrennte Restwerte je Spieler.
  3. Zugreihenfolge innerhalb und zwischen Teams (z. B. Wechsel nach jedem Turn).
  4. Geltung von In-/Out-Regeln (pro Team oder pro Spieler, z. B. Double In).
  5. Wer beginnt Legs/Sets; Verhalten bei Bust im Team.
  6. Statistik: Zuordnung zum Spieler, zum Team oder beides.
  7. Verhalten bei abwesendem Teamspieler, Pause und Abbruch.

## 6. Abnahmestrategie
MVP gilt erst als abgenommen, wenn die Muss-Anforderungen auf dem Ziel-PC mit realer Hardware nachweisbar erfüllt sind, die in `docs/05-testkonzept.md` vereinbarten Messschwellen erreicht werden und kritische Wiederherstellungs-/Korrekturtests bestehen. Teilfunktionen dürfen früher als Meilensteine abgenommen werden. Offene Unsicherheiten sind im Risikoregister zu führen.

## 7. Erweiterungen
Siehe `planning/erweiterungsregister.md`. Architektur soll Einzelwurf-Ereignisse, reproduzierbare Legs, austauschbare Spielmodi, Teams, Themes und Statistikauswertung ermöglichen, ohne diese Funktionen vorzeitig vollständig umzusetzen.
