# Browser-Tests

Im Verzeichnis `app` mit `.venv\Scripts\python.exe -m pytest -m browser` seriell ausführen.
Die Tests verwenden Firefox headless über WebDriver BiDi. E-144 dokumentiert die
Windows-Kontosperren durch Chromium-Starts mit neuen Profilen.

Pro pytest-Sitzung startet eine Firefox-Instanz mit temporärem Profil. Jeder Test
erhält einen eigenen Benutzerkontext und Tab. Fehlt Firefox unter
`C:\Program Files\Mozilla Firefox\firefox.exe`, meldet pytest die Browser-Tests
als übersprungen.

Touch-Gesten laufen als echte BiDi-Touch-Eingaben. Firefox 161 bietet über BiDi
keinen Override für die CSS-Medienabfrage `(pointer: coarse)`. Die betroffenen
Touch-Fälle der Viewport-Matrix markieren diese Einschränkung einzeln.
