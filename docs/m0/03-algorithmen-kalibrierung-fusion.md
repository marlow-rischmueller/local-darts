# M0 – Erkenntnisse zu Erkennung, Kalibrierung und Multi-Kamera-Fusion

Quellenangaben verweisen auf [`02-repository-befunde.md`](02-repository-befunde.md). Kennzeichnung wie dort: [Code], [Doku], [Annahme], [Offen].

## 1. Treffererkennung

### 1.1 Konvergentes klassisches Grundmuster
Alle funktionsfähigen klassischen Projekte (ThrowVision, OpenDartboard, FreeDart, opencv-steel-darts, LarsG21) folgen demselben Ablauf [Code]:

1. **Referenzbild** des Boards (ohne neuen Dart), meist über mehrere Frames gemittelt.
2. **Bewegung erkennen** (Differenz in reduzierter Auflösung), dann **warten bis Stillstand** (Stabilitätszähler/Korrelation).
3. **Differenzbild** Referenz ↔ aktueller Frame, Schwellwert, Morphologie, Konturen.
4. **Klassifikation** nach Fläche: Rauschen / Dart / Hand (Herausziehen).
5. **Spitze bestimmen** – Varianten: Linienfit + Achsenende (ThrowVision), RANSAC-Linie + Breitenprofil (FreeDart), entferntester Hüllpunkt (OpenDartboard), Harris-Ecken-Extremum (opencv-steel-darts), Dreieck-Fit (LarsG21).
6. **Projektion** in Boardkoordinaten und Segmentbestimmung über Polarkoordinaten (Radius → Ring, Winkel → Sektor).
7. **Referenz aktualisieren**, damit der gesteckte Dart Teil des Hintergrunds wird; bereits gewertete Positionen ausmaskieren.

Diese Schritte sind Standardverfahren der Bildverarbeitung (OpenCV-Dokumentation) und **nicht an ein bestimmtes Projekt gebunden**. Eine eigene Implementierung ist ohne Lizenzbindung möglich, sofern kein konkreter Code übernommen wird.

### 1.2 ML-Varianten
| Ansatz | Projekt | Eigenschaft |
|---|---|---|
| Keypoint-Pose je Kamera (YOLO11n-Pose) als **Ergänzung** zur klassischen Pipeline | ThrowVision [Code] | Modell nur bei erkanntem Dart; Ergebnis wird mit Linienfit kreuzvalidiert; klassischer Fallback bleibt |
| Keypoint-Pose je Kamera + Triangulation | lksmlr [Code] | Modell ersetzt Bewegungslogik vollständig; kein Zustandsautomat |
| Multi-View-Heatmap (3 Ansichten → 1 Netz) | AIDarts [Code] | Fusion implizit; erfordert identische Kamerageometrie im Training; Modell nicht verfügbar |
| Dart- **und** Board-Kalibrierpunkte als Objekte (Einzelkamera) | Dart Sense, DeepDarts [Doku] | Kalibrierung und Erkennung in einem Modell; frontal, Einzelkamera |

**Bewertung [Annahme]:** Für unser System ist der **hybride Ansatz** am risikoärmsten: Die klassische Zustandslogik (Bewegung, Stillstand, Hand, Board-leer) ist deterministisch und gut testbar; ein kompaktes Keypoint-Modell kann die Spitzenlokalisierung dort verbessern, wo der Linienfit schwach ist (dunkle Segmente, flache Blickwinkel, eng gruppierte Darts). Ob das Modell auf unserer Hardware tatsächlich besser ist, muss der isolierte ThrowVision-Test in M2 zeigen (Vergleich klassisch vs. hybrid auf identischen Daten).

### 1.3 Beobachtete Schwachstellen
- **Spitze vs. Flight verwechseln:** ThrowVision entscheidet über „näher am Boardzentrum“ mit mehreren Fallbacks [Code] – bei Darts nahe dem Bull und bei bestimmten Kamerawinkeln eine heuristische Annahme [Annahme].
- **Dunkle Segmente:** ThrowVision verlängert die Spitze bei dunklem Untergrund pauschal um 18 % der Blob-Länge [Code] – deutet auf systematische Unterschätzung der Spitze im Differenzbild hin [Annahme].
- **Eng gruppierte Darts:** Alle Projekte arbeiten mit Ausschluss-Radien um alte Darts; ThrowVision dokumentiert im Code, dass zu große Radien neue Darts „verschlucken“ [Code-Kommentar].
- **Latenz vs. Sicherheit:** Stabilitäts-, Sammel- und Bounce-out-Wartezeiten addieren sich (ThrowVision-Standard rechnerisch mehrere Sekunden) [Code].

## 2. Kalibrierung

| Stufe | Verfahren | Gefunden in | Einschätzung |
|---|---|---|---|
| Linsenverzeichnung | Schachbrett, `calibrateCamera`, Entzerrung | ThrowVision, lksmlr [Code] | Bei 100°-Optik vermutlich nötig [Annahme A-02]; einmalig je Kamera, solange Fokus/Optik unverändert |
| Board-Homographie | 4–8 Punkte (Doppel-/Triple-Ring an Drahtwinkeln), RANSAC | ThrowVision, AIDarts, FreeDart [Code] | Robust, wenn Punkte stimmen; manuell in 1–2 min je Kamera [Annahme] |
| Automatische Punktfindung (klassisch) | Rot/Grün-Segmentierung → Ellipsen → Drähte → Schnittpunkte | OpenDartboard (vollständig), ThrowVision `auto_ellipse.py`/`anchor_refine.py` (verfeinernd) [Code] | Machbar, aber licht- und boardabhängig; Orientierung (Lage der 20) ist der heikle Teil |
| Automatische Punktfindung (ML) | Detektor für „20“, „3“, Bull, Kalibrierpunkte | ThrowVision `ml_calibration.py`, Dart Sense [Code/Doku] | Löst die Orientierung direkt; Übertragbarkeit auf Blade 6/Plasma Ice [Offen] |
| Wiedererkennung bekannter Aufbauten | ORB-Features gegen gespeichertes Profil | ThrowVision `board_profile.py` [Code] | Gut für „Kamera leicht verstellt“ → Re-Kalibrierung ohne Nutzeraktion [Annahme] |
| Volle 3D-Pose | `solvePnP` aus Ring-/Drahtpunkten | OpenDartboard, lksmlr [Code] | Nötig für echte 3D-Fusion (Triangulation, Achsengeometrie); setzt Intrinsik voraus |

**Empfohlene Kalibrierstrategie zur Erprobung [Annahme]:** (1) Linsenkalibrierung einmalig je Kamera; (2) automatische Punktfindung (klassisch und ML-Variante vergleichen); (3) manuelle Fixpunkte als jederzeit verfügbarer Fallback mit Lupenansicht; (4) Plausibilitätsprüfung über Rückprojektion aller Ringe/Drähte und Kennzahl „Reprojektionsfehler in mm“; (5) ORB-/Merkmalsvergleich beim Start, um Verstellungen zu erkennen. Orientierung zusätzlich über **Kreuzkonsistenz der drei Kameras** prüfen (alle drei müssen dieselbe Lage der 20 ergeben).

## 3. Multi-Kamera-Fusion

### 3.1 Befund
| Projekt | Fusion | Verhalten bei Widerspruch |
|---|---|---|
| ThrowVision | Maskenschnitt → Mehrheit → Ausreißer → gewichteter Mittelwert → Ring-Snapping | Einzelkamera-Fallback: **liefert trotzdem ein Ergebnis** [Code] |
| OpenDartboard | Label-Mehrheit | erste Kamera; ohne Ergebnis „MISS“; ohne Orientierung „20“ [Code] |
| FreeDart | Cluster ≤ 30 px + gewichtete Abstimmung, Retry je Kamera | bricht ab, wenn alle Kameras nichts sehen [Code] |
| lksmlr | paarweise Triangulation, Mittelwert | `success: false` bei < 2 Kameras [Code] |
| opencv-steel-darts | gleiches Ergebnis oder Kamera mit mehr Ecken | liefert immer ein Ergebnis [Code] |

**Kernerkenntnis:** Keine Lösung liefert ein **kalibriertes Unsicherheitsmaß**, das zwischen „buchen“ und „zur Prüfung vorlegen“ unterscheidet. Für F-06/F-08 (kein erfundener Treffer, keine stille Falschbuchung) ist das eine Eigenentwicklung bzw. Erweiterung. Welches Fusionsverfahren das leisten soll, ist offen (O-19); Kandidaten in §3.3.

### 3.2 Achsenschnitt-Fusion – EXPERIMENTELLE HYPOTHESE (H-F1)
> **Status: experimentelle Hypothese, weder implementiert noch validiert.** Sie ist **keine** technische Baseline und darf erst nach mathematischer Prüfung **und** experimenteller Validierung als solche gelten (M0-Review 18.10.2026). Eine eigene Fusionsimplementierung wird in M0 nicht erstellt.
>
> *Korrektur gegenüber der ersten Fassung:* Die frühere Formulierung legte nahe, die Achse lasse sich einfach per Homographie auf die Boardebene projizieren, und bei Kameras im 120°-Abstand gebe es „immer“ ein gut konditioniertes Kamerapaar. Beides ist so nicht haltbar. Eine im Bild erkannte 2D-Achse liefert per Homographie **weder** die räumliche Achse **noch** den Eintrittspunkt, sondern unter den unten genannten Annahmen nur **eine Gerade auf der Boardebene, auf der der Eintrittspunkt liegen sollte**. Die Konditionierung hängt von der konkreten Geometrie ab (siehe unten).

**Idee.** Der Eintrittspunkt T des Darts liegt auf der Boardebene π; Barrel, Schaft und Flight liegen darüber. Aus mehreren Kameras wird T als Schnitt von Geraden bestimmt, die aus der jeweils sichtbaren Dartachse abgeleitet sind. Das soll auch funktionieren, wenn die Spitze selbst verdeckt ist.

**Modellannahmen (alle müssen gelten):**
- (a) Lochkameramodell nach exakter Linsenentzerrung, d. h. Intrinsik K und Verzeichnungsparameter sind bekannt.
- (b) Das Board ist eben, und die Homographie H_i (entzerrtes Bild von Kamera i → Boardebene) ist exakt; gleichwertig sind bekannte Kameraposition und -orientierung (R_i, t_i) relativ zum Board.
- (c) Das Kamerazentrum C_i liegt nicht in der Boardebene.
- (d) Der Dart ist starr und gerade. Seine räumliche Achse L ist eine Gerade, die π im Eintrittspunkt T schneidet.
- (e) Die im Bild bestimmte 2D-Linie l_i ist die **perspektivische Projektion von L**, nicht bloß eine Näherung aus der Silhouette.

**Herleitung unter (a)–(e).** Alle Sichtstrahlen von C_i durch Punkte von l_i liegen in der Ebene Π_i, die von C_i und L aufgespannt wird. H_i bildet jeden Bildpunkt auf den Schnitt seines Sichtstrahls mit π ab, also l_i auf die Gerade g_i = Π_i ∩ π. Da T ∈ L ⊂ Π_i und T ∈ π, gilt T ∈ g_i. Zwei nicht parallele Geraden g_1, g_2 schneiden sich daher in T.

Äquivalente 3D-Formulierung mit (K_i, R_i, t_i) aus einer PnP-Kalibrierung:
- Rückprojektion von l_i ergibt die Ebene Π_i.
- Π_1 ∩ Π_2 ergibt die räumliche Achse L.
- L ∩ π ergibt T.

Mit drei Kameras erhält man zusätzlich eine **Konsistenzbedingung**: Die drei Ebenen müssen eine gemeinsame Gerade haben bzw. die drei g_i einen gemeinsamen Punkt.

**Ergebnis der mathematischen Prüfung:** Der Kern ist unter (a)–(e) projektiv-geometrisch schlüssig. Mit einer Kamera ist T nicht bestimmbar (nur eine Gerade). Die praktische Zuverlässigkeit hängt an Annahmen, die in der Realität nur näherungsweise gelten:

| Fehlerquelle | Wirkung | Bemerkung |
|---|---|---|
| (e) verletzt: Silhouette ≠ Achsprojektion | Systematischer Versatz von l_i | Die Mittellinie der Konturkanten eines Zylinders fällt unter Perspektive nicht exakt mit der projizierten Achse zusammen. Flights (breit, verdreht), asymmetrische Barrels und gebogene Schäfte verfälschen einen Linienfit über den ganzen Blob. Gegebenenfalls nur Barrel-/Schaftpixel verwenden. [Annahme] |
| Extrapolation | Winkelfehler wird verstärkt | Die abgebildeten Achsenpunkte liegen auf g_i abseits von T. T wird außerhalb des beobachteten Abschnitts extrapoliert; der Querfehler beträgt näherungsweise Winkelfehler × Extrapolationsdistanz. Rein rechnerisch ergeben 1° und 100 mm etwa 1,7 mm – bei 8 mm breiten Doppel-/Triple-Ringen relevant. |
| Degenerierte Geometrie I | l_i wird zum Punkt bzw. kurzen Segment | Die Kamera blickt nahezu entlang der Dartachse. |
| Degenerierte Geometrie II | Schleifender Schnitt, große Unsicherheit | g_1 und g_2 sind nahezu parallel. Für einen senkrecht steckenden Dart verläuft g_i durch T und den Fußpunkt der Kamera auf π. Liegen T und zwei Kamerafußpunkte nahezu auf einer Linie, ist das Paar schlecht konditioniert. Ob mit drei Kameras im ~120°-Abstand für **jede** Boardposition ein ausreichend konditioniertes Paar existiert, hängt von Abständen und Dartneigung ab und ist **zu simulieren**, nicht anzunehmen. |
| Kalibrierfehler | Verschiebung und Verdrehung aller g_i | Fehler in K, Verzeichnung oder H_i; Geraden bleiben nur nach guter Entzerrung gerade (100°-Optik, A-02). |
| Verdeckung und Segmentierung | Kurzes oder falsches Achssegment | Neuer Dart überlappt ältere Darts oder die Hand; ein kurzes sichtbares Segment vergrößert den Winkelfehler. |
| Unsicherheit der Achsenerkennung | Muss explizit modelliert werden | Für ein Unsicherheitsmaß sind Kovarianzen der Linienparameter und deren Fortpflanzung bis T nötig. |
| Bewegung | Fehlerhafte Achse | Der Dart schwingt nach dem Einschlag; Auswertung erst nach Stillstand. |

**Validierungsplan (nur nach Freigabe, frühestens M3/M5):**
1. Numerische Simulation mit realistischer Kamerageometrie (aus M1b/M2), Dartmodell, Neigungen und Rauschen. Ziel: Fehlerfortpflanzung und Konditionierung je Boardposition ermitteln.
2. Offline-Auswertung auf M1a-/M1b-Aufnahmen gegen Ground Truth.
3. Vergleich mit den Alternativen aus §3.3 auf identischen Daten.

**Bezug zu ThrowVision:** Die „Cross-camera mask intersection“ (Schnittmenge der per Homographie auf die Boardebene projizierten Dart-Masken) nutzt implizit einen verwandten Effekt [Code + Annahme]. Sie unterliegt denselben Einschränkungen und ist ebenfalls nicht validiert.

### 3.3 Alternative und ergänzende Fusionsverfahren
| ID | Verfahren | Voraussetzung | Stärken | Schwächen | Vorkommen |
|---|---|---|---|---|---|
| F1 | Label-Mehrheitsentscheid je Kamera | Segmentlabel je Kamera | einfach, robust gegen einzelne Ausreißer | ignoriert Geometrie; schwach an Segmentgrenzen; Patt bei 3 verschiedenen Labels | OpenDartboard, ThrowVision (Teil) [Code] |
| **F2** | **Punktfusion unabhängig geschätzter Trefferpunkte mit Konfidenz- und Konsistenzprüfung**: je Kamera Trefferpunkt p_i in mm (über Spitze/Keypoint und H_i) plus Konfidenz bzw. Kovarianz Σ_i (anisotrop: größere Unsicherheit entlang der Blickrichtung) → robuste Kombination (gewichteter Mittelwert/Median, Ausreißerverwerfung z. B. über Mahalanobis-Distanz) → Konsistenztest der Residuen → Wahrscheinlichkeit des Segments aus der Unsicherheitsellipse | sichtbare Spitze in ≥ 1 (besser ≥ 2) Kameras | nah an bestehenden, praktisch erprobten Verfahren; liefert direkt ein Kriterium „buchen vs. `NEEDS_REVIEW`“ (F-07/F-08) | verdeckte Spitzen nur über andere Kameras; Kovarianzen müssen empirisch bestimmt werden | Grundidee bei ThrowVision/FreeDart (ohne explizite Kovarianz) [Code]; Erweiterung [Annahme] |
| F3 | Triangulation von Spitzen-Keypoints | Spitze in ≥ 2 Kameras sichtbar, volle Kalibrierung | 3D-Konsistenzprüfung | da die Spitze auf der Boardebene liegt, bringt sie gegenüber F2 vor allem eine Plausibilitätsprüfung (Höhe ≈ 0) | lksmlr [Code] |
| F4 | Masken-Schnittmenge in der Boardebene | Differenzmasken je Kamera | nutzt Schaft-Information implizit | heuristisch; Schwellen und Fehlerfälle unklar | ThrowVision [Code] |
| F5 | Lernbasierte Multi-View-Fusion | eigenes Modell und eigener Datensatz für exakt diese Kamerageometrie | kann Verdeckungen implizit lernen | Datenaufwand; schwer erklärbar; Modell nicht verfügbar | AIDarts [Code] |
| H-F1 | Achsenschnitt (§3.2) | Annahmen (a)–(e) | verdeckte Spitzen grundsätzlich lösbar | siehe §3.2 | experimentell |

**Vorläufige Einschätzung [Annahme]:**
- In M2 wird ThrowVisions bestehende Fusion als Ist-Baseline gemessen.
- **F2** ist der naheliegende erste eigene Kandidat, weil er auf erprobten Einzelkamera-Schätzungen aufbaut und das geforderte Unsicherheitskriterium liefert.
- H-F1 könnte später als **zusätzliche Beobachtung** in F2 einfließen (Linienbedingung für Kameras ohne sichtbare Spitze), aber erst nach erfolgreicher Validierung.
- Die Entscheidung fällt in M3 (O-19).

### 3.4 Synchronisation und Kamerazuordnung
- Keine Hardware-Synchronisation; ruhende Darts machen sie weitgehend unnötig, wenn erst nach Stillstand ausgewertet wird [Annahme]. Zeitstempel je Frame sind trotzdem für Diagnose und Latenzmessung nötig.
- Alle Projekte ordnen Kameras per OpenCV-Index zu [Code]; Indizes können sich nach Neustart/Umstecken ändern (Testszenario 8). Empfehlung: Identifikation über USB-Portpfad (Windows-Geräteinstanzpfad) [Annahme, in M1b prüfen] plus visuelle Plausibilisierung über die Board-Orientierung.

## 4. Board-Leer-Erkennung / Turn-Ende
- ThrowVision: Takeout-Zustand nach dem 3. Dart, Hand-Erkennung mit Hysterese, Neuaufnahme der Referenz [Code].
- FreeDart: Entnahme-Monitor gegen gespeicherte „leere“ Baseline je Kamera [Code].
- AIDarts: periodische Neubewertung, solange Darts stecken [Code].
- **Erkenntnis:** Robust ist der Vergleich gegen eine **gespeicherte Leer-Referenz** (nicht nur gegen den letzten Frame), mit Übereinstimmung **aller** verfügbaren Kameras über eine Mindestdauer. Lichtdrift erfordert eine kontrollierte Nachführung dieser Referenz, wenn das Board sicher leer ist [Annahme].
