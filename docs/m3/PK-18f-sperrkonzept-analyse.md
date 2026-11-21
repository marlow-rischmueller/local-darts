# PK-18f: Sperrkonzept – Ursachenanalyse (Teil 1, Manager)

Stand 21.11.2026. Auftrag E-61 (1): vor jeder Zustandslogik Ursachen, Zustandsübergänge, Gegenbeispiele und Abnahmekriterien.
Dieser Teil enthält die belegten Ursachen der beiden Startsperren aus Live-Test 1. Zustandsmodell, Gegenbeispiele und
Abnahmekriterien folgen in Teil 2 (Designsession, unabhängig geprüft) vor der Implementierung.

## Sperre 18:38 (Lauf `2026-11-21T173819-673872Z-9df2c982…`)
- Ablauf: Worker `_arm` (`live.py`) baut den Automaten und setzt mit `machine.set_empty_reference(frames)` den **ersten
  vollständigen Bildsatz** als Leer-Referenz, als Basis und als Vergleichsbild (`machine.py:196`). Geprüft werden vorher nur
  Frische, Bildinhalt-Identität (Merkmalsabgleich, `identity_method: bildinhalt`, Drift < 1 px) und Kompensation.
- S15 lieferte in den ersten ~6 s farbstichige Bilder (Weißabgleich nach Kamerastart; `before-S15` Mittel 175,6 gegen 167,1).
  Die **Referenz selbst war damit falsch**. Danach weicht jedes normale Bild großflächig ab: `_evaluate` → `grosse_abdeckung`
  (S15 51 792 px, S16/S20 ≈ 0) → `UNBEKANNT`. `_near_empty` vergleicht gegen dieselbe falsche Referenz und wird nie wahr →
  kein `referenz_bestaetigt`, keine Selbstheilung. Einziger Ausweg: Leerbild neu aufnehmen (Nutzer).
- Kernursache: **Referenz ohne Plausibilisierung gegen die Kalibrierreferenz und ohne Einregelwartezeit.** Gleichmäßige
  Farb-/Helligkeitsänderung wird nicht von einer Abdeckung unterschieden.

## Sperre 19:06 (Lauf `2026-11-21T190130-837745Z-9975609926324fc9810d24d9d228c615`)
- Ablauf: Server mit PATH ohne Git um 19:01 gestartet; Worker `hello` 19:01:30, bereit 19:01:37 **ohne Spielbindung**
  (`binding = 0`). Erst um 19:06:25 kam `reset_visit` (Bindung 1). Danach **kein** Board-Ereignis bis zur manuellen
  Leerbildaufnahme 19:07:18.
- Code: Der Automat bestätigt LEER schon vor der ersten Bindung (kein Ereignis wird gesendet, Bindung 0). Bei Bindung 1
  ruft `reset_visit` → `_rebase` → `self._board` bleibt LEER, `confirmed_empty` bleibt wahr → kein neues
  `referenz_bestaetigt` aus dem Automaten. `_resend_leer` (`live.py:935`) würde es nachliefern, schließt aber genau diesen
  Fall aus: „Vor der ersten Marke unterdrücktes LEER wird beim ersten Binden nicht nachgeliefert“
  (`not untrusted and leer_binding is None and rebinds <= 1`, seit PK-08b `520aecb`). Die App wartet auf LEER und zeigt
  „Automatik gesperrt“.
- Vergleich Lauf `2026-11-21T184346…`: dort kam die Bindung vor dem ersten bestätigten LEER → LEER wurde regulär gemeldet.
- Kernursache: **Reihenfolgeabhängigkeit Bereitschaft ↔ erste Bindung.** Mit PK-18a (Worker läuft über Spiele hinweg) wird
  „bereit ohne Bindung“ der Normalfall – die Regel muss in 1.3 neu entschieden werden (warum PK-08b sie einführte, ist in
  Teil 2 zu klären; vermutlich Schutz davor, ein vor der Bindung bestätigtes LEER einem neuen Spiel zuzuschreiben).

## Unterscheidung für Teil 2 (Vorgabe E-61)
- **Leer verifiziert:** frische Bilder aller Kameras, Identität bestätigt, ruhig über Mindestdauer, Abgleich gegen eine
  plausibilisierte Referenz (Kalibrierreferenz nach Helligkeits-/Farbausgleich) ohne Restobjekt in den erforderlichen Sichten.
- **Bekannter Spielzustand:** Darts dieses Durchgangs bekannt, Board nicht leer; Entnahmen/Teilentnahmen verfolgt.
- **Unbekannt:** alles andere; bleibt kontrolliert gesperrt mit verständlicher Wiederherstellung.
- Gegenbeispiele, die Teil 2 abdecken muss: Hand ruhig auf dem Board (B5), steckender Dart beim Kamerastart, Dart nur in einer
  Sicht, Farbstich nur einer Kamera, langsame Helligkeitsdrift, Lichtring an/aus, Bindung während Bewegung, Kameraausfall
  während Bestätigung, unverändertes Bild nach Sperre (beweist nichts).
