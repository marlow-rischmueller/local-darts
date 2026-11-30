# Einen Spielmodus hinzufügen

1. Lege in `app/src/localdarts/game/modes/` eine Datei für den Modus an. Implementiere `Rules` und beschreibe Felder, Grenzen, Standardwerte, Vorschau- oder Freigabestatus sowie Team- und Bot-Unterstützung in einem `ModeSpec`. Dort hängen auch die Auswertung und bei Bedarf Ausgaben für Berichte oder Bots.
2. Registriere den `ModeSpec` mit einer Zeile in `game/modes/registry.py`. Das Startformular übernimmt die Felder aus `GET /api/modes`. Gib in `RulesView.presentation.cards` je Spieler oder Team `value` und `detail` an. Bei Bedarf ergänze `goal`, `progress` und je Dart `DartView.effect`. Erst wenn die gemeinsame Karte eine Darstellung nicht abdeckt, ergänze einen Adapter in `static/modes/`.
3. Lege ein Regelblatt unter `docs/regeln/<modus>.md` an. Beschreibe Ablauf, Sieg, Grenzfälle und Korrekturen und ergänze deterministische Beispielspiele.
4. Ergänze die Beispielspiele in einer eigenen Testdatei. Hinterlege in `ModeSpec.finish_example` die Aufnahmen eines Standardspiels mit A und B, das erwartete Ergebnis und das Ersatzfeld, mit dem eine Korrektur des letzten Darts das Spiel wieder öffnet. Die Vertragstests greifen für jeden Registry-Eintrag automatisch auf dieses Beispiel zu.
5. Gib fachlichen Regeländerungen eine neue `rules_version`. Alte Versionen bleiben in der Registry, damit gespeicherte Partien dieselbe Wertung behalten.
