# PK-17a: Machbarkeit Autodarts Desktop als paralleler, lesender Referenzgeber

Stand: 11.11.2026. Rein lesende Prüfung (keine Prozesse, keine Kamera, keine Tokens/Konfig gelesen, keine Netzwerkaufrufe an lokale Ports).

Legende: **[N]** nachgewiesen (Quelle/lokaler Beleg), **[P]** plausibel, ungeprüft, **[X]** nicht möglich/ausgeschlossen, **[?]** offen.

## Lokaler Befund (alle [N], eigene Messung 11.11.2026)
- Installiert: "Autodarts Desktop" **2.1.1** (Registry Uninstall, Publisher Autodarts), Velopack-Installation unter `%LOCALAPPDATA%\autodarts-desktop` (`current\autodarts-desktop.exe` 28 MB, `slint_cpp.dll`, Paket `autodarts-desktop-2.1.1-win-amd64-full.nupkg`, installiert/aktualisiert 03.11.2026). Startmenü-Eintrag vorhanden.
- Daten: `%APPDATA%\Autodarts\Desktop\` mit `calibration.json` (4,2 KB, 07.11.2026), `config.toml`, `tokens.json` (nicht geöffnet), `ui.toml`. Zusätzlich `%APPDATA%\Autodarts Desktop\` (Chromium-/Electron-Reste vom 23.10.2026, vermutlich frühere Version).
- Es existiert demnach eine Kalibrierung (07.11.2026) und ein gespeicherter Login (tokens.json vorhanden, Inhalt unbekannt).
- Zur Prüfzeit: **kein** Autodarts-Prozess, **kein** Listener auf 3180/3181/8080/3000. Keine Logdateien gefunden.
- Nicht geprüft: Inhalt von config.toml/calibration.json, mitgelieferte `autodarts`-Kernkomponente (Desktop lädt sie vermutlich nach; [?]).

## Quellen
- Docs (Redirect docs.autodarts.io -> autodarts.diy bzw. docs.autodarts.com): https://autodarts.diy/getting-started/first-startup/ , https://docs.autodarts.com/
- Nutzungsbedingungen: https://autodarts.com/legal/terms-app
- Community-Docs (GPL-3.0, Fork): https://github.com/axel-h/autodarts-docs
- darts-caller: https://github.com/lbormann/darts-caller , darts-extern: https://github.com/lbormann/darts-extern
- Browser-Extension "Tools for Autodarts" (DeepWiki-Analyse, Sekundärquelle): https://deepwiki.com/creazy231/tools-for-autodarts/3.4-data-flow-and-websocket-communication
- Unvollständig abgerufen (HTTP 429/Timeout): DeepWiki-Hauptseite, Rohquelltext darts-caller (Subscribe-Nachrichten, Wurf-Parsing).

## 1. Version
- Lokal 2.1.1 **[N]**. Neueste Version/Changelog nicht geprüft **[?]**. AGB §2.4 verlangt Nutzung der jeweils aktuellen Version **[N]** (Update-Zwang kann Verhalten ändern).
- Board Manager (Browser, Port 3180) gehört zur Version 0.x und wird "ab Version 2 nicht mehr unterstützt"; Funktionen sind im Desktop-Fenster bzw. Terminal **[N]** (autodarts.diy first-startup). Der Port 3180 ist daher für 2.1.1 vermutlich **nicht** relevant **[P]**.

## 2. Treffer auslesbar?
- Autodarts liefert Treffer an Autodarts-Dienste; Drittprojekte (darts-caller, darts-extern, Tools for Autodarts) lesen sie **über die Cloud-Schnittstelle** mit Account-Login **[N]** (darts-caller: `-U/-P/-B` = E-Mail, Passwort, Board-ID; Endpunkt `wss://api.autodarts.io/ms/v0/subscribe`, Login `https://login.autodarts.io/`, Keycloak-Realm "autodarts"; Quelltextauszug darts-caller.py).
- Eine **lokale** Wurf-Schnittstelle von Desktop 2.1.1 ist in keiner gefundenen Quelle dokumentiert **[?]**. Prüfbar nur per Laufzeitbeobachtung (Listener nach Start, nur mit Freigabe).

## 3. Koordinaten
- Wurfobjekt laut Sekundärquelle: `segment` (name, number, bed, multiplier) und **optionales** `coords` (X/Y "on board"); bis zu 3 Würfe pro Turn **[N, Sekundärquelle]**.
- Einheit, Ursprung, Achsenrichtung, Skalierung: **nicht dokumentiert [?]**. Hinweis: darts-caller enthält eine Tabelle `FIELD_COORDS` mit Werten wie S1 = (0,2415; 0,7348), "25" = (0,0628; 0,0179) – das deutet auf normierte Koordinaten (Größenordnung 0..1, evtl. Boardmitte nicht im Nullpunkt) **[P]**; dies ist eine Tabelle des Caller-Projekts, kein Beleg für das Autodarts-Format.
- Zeitstempel, Dartnummer, Korrekturen als Events (Korrektur/Takeout): in Quellen nicht belegt **[?]**; Dartnummer ergibt sich plausibel aus der Position in der Wurfliste **[P]**.
- Koordinaten könnten fehlen ("optional") und sind durch Autodarts-Kalibrierung (calibration.json) geprägt; für Kalibrier-/Fehlervergleich eigener Messungen wäre eine Abbildung auf mm nötig **[P]**.

## 4. Schnittstelle
- Cloud-WebSocket (Kanäle laut Sekundärquelle: `autodarts.matches`, `autodarts.boards`) mit OAuth/Keycloak-Token **[N, Sekundärquelle]**. Genaue Nachrichtenformate (Subscribe, Events) nicht vollständig belegt **[?]**.
- 2FA muss laut darts-caller-README für den Login deaktiviert werden **[N]** (sicherheitlich unerwünscht).
- Lokale API/Port von 2.1.1: **[?]**, keine Quelle.

## 5. Lokal oder online?
- Erkennung läuft lokal (AGB §1.1: Erkennungssoftware "operates locally"), Ergebnisse gehen an Autodarts Play **[N]**. Account und Board-ID/API-Key sind für Einrichtung nötig **[N]**. Das Auslesen durch Dritte erfolgt über die Cloud **[N]**, also **nicht offline**. Für eine offlinefähige Zielanwendung (Projektleitplanke) ungeeignet als Laufzeitabhängigkeit; als gelegentliche Referenz bei Internet akzeptabel.

## 6. Paralleler Kamerazugriff
- Keine Quelle zu Exklusivität gefunden **[?]**. Windows-USB-Kameras (UVC) werden nach üblichem Verhalten von DirectShow/Media Foundation i. d. R. exklusiv geöffnet **[P]**; zwei Prozesse gleichzeitig auf dieselben drei OV9732 sind daher **unwahrscheinlich**. Autodarts nutzt bis zu 3 Kameras und eigene Kalibrierung.
- Mögliche Wege (alle ungeprüft): Kameras abwechselnd betreiben (nie gleichzeitig), virtuelle Kamera/Splitter (zusätzliche Software, Latenz, Treiberrisiko) **[P]**; Replay/Import-Funktion in Desktop: nicht gefunden **[?]**.
- Test wäre nur mit Hardware zu belegen (Freigabe nötig; Kamerafreigabe/Autodarts-Start war hier ausdrücklich ausgeschlossen).

## 7. Alternativen
- Reihenfolge-Aufnahme: eigene Aufnahme (vorhanden, Format v1) und Autodarts **nacheinander** je Wurf-Session betreiben, Treffer manuell vergleichen **[P]**.
- Manuelle Referenz: Nutzerkorrektur/Ground-Truth über unsere UI (bereits Projektweg) **[N]** (Projektdokumente).
- Zweites Kamerasystem oder Dartboard-Lesung per Autodarts-Web-UI: Screenshot/Beobachtung **[P]**.
- Eigenes Kalibrier-/Vergleichsbild ohne Autodarts als Referenz bleibt der robusteste Weg.

## 8. Gemeinsame Dartboard-Anzeige
- Eine gemeinsame Anzeige beider Systeme setzt gleichzeitige Datenlieferung voraus (Cloud-Login, Koordinatenabbildung, Zeitsynchronisation) **[P]**; derzeit nicht belegt machbar, wegen Punkt 3 (Einheit/Ursprung unbekannt) und Punkt 6.
- Alternativ nachträglicher Vergleich (Offline-Auswertung) statt Live-Overlay **[P]**.

## 9. Speicherung als Referenzdaten
- Technisch plausibel (JSON-Log pro Wurf) **[P]**, rechtlich kritisch: AGB verbieten laut Zusammenfassung "automated or indirect use through third-party software" (§3.2(1), §6.1: nur mit schriftlicher Genehmigung), "extracting data from the Autodarts Play Services" (§3.2(4)), Umgehung/unautorisierte Verbindungen (§3.2(3),(5)), Reverse Engineering (§3.6) und nur private, nicht-kommerzielle Nutzung (§3.2/3.4) **[N, Zusammenfassung des AGB-Textes durch Abrufmodell; Wortlaut vor Entscheidung selbst prüfen]**. Das automatisierte Auslesen über Cloud-API per eigenem Client ist damit wahrscheinlich AGB-widrig, solange keine schriftliche Freigabe vorliegt **[P]**. Sicherer: Autodarts schriftlich um Genehmigung bitten oder auf manuelle Referenz ausweichen.
- darts-caller/darts-extern: Lizenz nicht erkennbar (kein LICENSE im Listing) **[N]** => nicht kopieren/übernehmen. AutodartsClient und Community-Docs: GPL-3.0 **[N]** (Projektregel: keine GPL-Bindung ohne Freigabe).
- Persistierte Daten gehören nach `%USERPROFILE%\LocalDartsData`, nie in Git (Projektregel).

## 10. Aufwand (Schätzung, ungeprüft)
- Klärung lokale Schnittstelle (Port-Beobachtung beim Autodarts-Start, nur mit Freigabe, ohne Kameras parallel): ca. 0,5 Tag.
- Cloud-Client lesend + Mapping Koordinaten + Speicherung: ca. 2-4 Tage, **nicht empfohlen** vor Klärung AGB.
- Kamera-Parallelbetrieb (Treiber/Splitter): unklar, hohes Risiko.

## Fazit
Nachgewiesen: Autodarts Desktop 2.1.1 installiert, aktuell nicht laufend; Treffer samt Segment (und optionalen Koordinaten) sind nur über Cloud-WebSocket mit Account-Login bekannt; AGB beschränken Drittzugriff. Nicht belegt: lokale API, Koordinateneinheit/-ursprung, paralleler Kamerazugriff (nach UVC-Normalverhalten unwahrscheinlich). Empfehlung: kein Parallelbetrieb planen; Autodarts nur als manuell/sequenziell verglichene Referenz oder nach schriftlicher Genehmigung.
