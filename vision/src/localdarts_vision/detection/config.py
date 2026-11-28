"""PK-05 Schwellen der Erkennung (Teil a). Alle Zahlen sind benannt und änderbar."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DetectionConfig:
    axis_method: str = "pca"          # pca (bisheriger Fit) oder hough
    position_method: str = "supported_pair"  # unsichere Position ohne Endpunktveto; alternativ end_supported
    axis_close: bool = True          # getrennte Dartstücke vor dem Achsfit gruppieren (PK-16i-1)
    max_dart_length_mm: float = 180.0  # physische Obergrenze inkl. Reserve für einen rund 150-mm-Dart; in Bildpixel umgerechnet
    join_gap_fraction: float = 0.4    # maximale freie Lücke als Anteil der plausiblen Dartlänge im Bild (kein Boardebenen-Abstand)
    join_gap_support_ratio: float = 3.0  # freie Lücke höchstens dreimal so lang wie das kürzere belegte Stück: mindestens 1/4 lokale Längsevidenz
    max_group_pieces: int = 256       # Arbeitsbudget nach Flächen-/Entfernungsfilter; darüber nur Hauptfläche, ausdrücklich unsicher
    axis_pixel_error_px: float = 1.0  # Untergrenze Lokalisierungsfehler je Achsenende, vor mm-Fehlerfortpflanzung
    axis_shape_error_px: float = 70.0  # Formfehler der Achse: Pixelbudget mindestens dieser Wert / Streckung (eingefroren Runde 4, Reserve 1,46, siehe PK-05-erkennung.md)
    hough_min_length_px: int = 12     # vier 3-px-Abschnitte für einen Achsenkandidaten
    hough_max_gap_px: int = 6         # höchstens zwei fehlende Abschnitte überbrücken
    hough_votes: int = 8             # acht Stützpixel, analog tip_piece_min_px
    hough_theta_deg: float = 1.0     # Winkelraster; halber Bin geht ins Fehlerbudget ein
    # Bildverarbeitung je Kamera
    diff_threshold: int = 25          # Grauwertdifferenz (max. über Farbkanäle), ab der ein Pixel als geändert gilt
    min_area_px: int = 120            # kleinere Struktur: "zu_klein"
    max_area_px: int = 60000          # größere Änderung (Hand, Licht): "zu_gross"
    noise_area_px: int = 20           # unter dieser Fläche zählt eine Struktur als Rauschen: "keine_aenderung"
    close_kernel_px: int = 5          # Schließen, um Dart-Teile zu verbinden
    min_elongation: float = 2.5       # Länge / mittlere Breite, darunter "nicht_laenglich"
    shaft_width_factor: float = 2.5   # Achsfit nutzt Abschnitte bis dieses Vielfache der Spitzenbreite
    shaft_min_fraction: float = 0.3   # mindestens dieser Längenanteil ab der Spitze fließt in den Achsfit ein
    end_fraction: float = 0.25        # Anteil der Länge an jedem Ende für den Breitenvergleich (Spitze = schmaler)
    slice_px: float = 3.0             # Abschnittsbreite entlang der Achse
    end_min_px: int = 3               # so viele Pixel auf 3 px Achsenlänge gelten als Ende der Struktur (Mindestbelegung)
    tip_band_px: float = 6.0          # halbe Breite des Bandes um die verlängerte Achse für abgetrennte Spitzen
    tip_band_len_px: float = 40.0     # kurzes Baseline-Kompatibilitätsband; neue lange Gruppen erhalten Zuordnungszweifel
    tip_piece_min_px: int = 8         # kleinere Stücke sind Rest- oder Schattenpixel und zählen nie
    tip_piece_inside: float = 0.8     # Mindestanteil der Stückpixel im kurzen Kompatibilitätsband
    tip_zone_px: float = 15.0         # so weit ab dem Spitzenende braucht die Struktur eigene Texturevidenz
    shadow_gains: tuple[float, ...] = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2)  # Raster der Abdunklung; einfarbiger Dart scheitert an der Korrelation
    shadow_band: float = 4.0          # zulässige Abweichung von der Kennlinie (Grauwerte)
    fork_gap_px: float = 6.0          # Lücke quer zur Achse ab dieser Breite trennt zwei Strukturen
    fork_fraction: float = 0.4        # Längenanteil mit Lücke, ab dem zwei Darts vermutet werden (Replay-Einzelwürfe: höchstens 0,33)
    core_start: float = 0.15          # Körperbereich ab diesem Längenanteil ab der Spitze
    core_end: float = 0.6             # bis zu diesem Längenanteil
    core_quantile: float = 25.0       # Perzentil der Abschnittsbreiten im Körperbereich
    max_core_width_mm: float = 10.0   # breiter: zwei Darts ohne Lücke (Abstimm-Sweeps: Einzeldart P99 9,3 mm, Paar ab 12 mm)
    min_core_width_mm: float = 3.0    # schmaler: kein Dartkörper, z. B. Flightkante (Abstimm-Sweeps: SICHER ab 6,0 mm, Flightkante 1,7 mm)
    fork_tip_slices: int = 2          # zwei benachbarte 3-px-Abschnitte mit geteiltem Schaft: mehrdeutig
    # Fusion
    agreement_mm: float = 6.0         # Spitzen innerhalb dieser Entfernung stimmen überein
    min_axis_angle_deg: float = 8.0   # darunter gelten Achsen als fast parallel
    min_wire_margin_mm: float = 4.0   # Mindestabstand zum Draht für SICHER (zusätzlich zu spread_mm)
    plausible_radius_mm: float = 260.0   # Boardprojektion der Spitze weiter außen: das andere Achsenende gewinnt
    end_width_ratio: float = 1.4         # darunter gilt der Breitenunterschied der Enden als unklar (Spitze mehrdeutig)
    light_corr: float = 0.85             # normierte Korrelation Vorher/Nachher im Kandidaten: Boardtextur bleibt erhalten
    light_min_texture: float = 6.0       # Mindeststreuung der Vorher-Grauwerte, ab der die Korrelation aussagekräftig ist
    planar_angle_deg: float = 8.0        # Achsen aller Kameras unter diesem Winkel: Muster liegt in der Ebene (nur ab 3 Kameras)
    structure_residual: float = 0.05     # Anteil Pixel außerhalb des Dart-Bandes, ab dem eine zweite Struktur vermutet wird
    min_second_area_px: int = 120        # zweite Struktur mindestens so groß: mehrdeutig
    second_area_fraction: float = 0.5    # zweite getrennte Struktur mindestens so groß wie dieser Anteil der größten: mehrdeutig
    sicher_spread_mm: float = 3.0        # SICHER: Die gemeldete Spitze einer Kamera darf höchstens so weit vom Ende ihrer eigenen Achse liegen
    axis_residual_mm: float = 3.0        # SICHER: größter Querabstand der Achsen zum gemeinsamen Schnitt
    max_tip_gap_mm: float = 40.0         # SICHER: größter Abstand Endpunkt-Schnitt je Kamera (Länge von Spitze und Schaft)
    outlier_tip_mm: float = 20.0         # Endpunkt so weit vom Schnitt zweier einiger Kameras: mehr als Parallaxe, Ausreißer
    sicher_min_cameras: int = 3          # SICHER braucht so viele Kameras mit gefundener Achse
    sat_high: int = 253                  # Pixel mit allen Kanälen >= sat_high gelten als gesättigt
    sat_low: int = 4                     # Pixel mit allen Kanälen <= sat_low gelten als abgedunkelt
    sat_fraction: float = 0.2            # ab diesem Anteil gesättigter Kandidatenpixel ist die Texturprüfung unbekannt
    const_after_std: float = 1.0         # Nachherwerte mit kleinerer Streuung gelten als konstant (Textur unbekannt)
    light_lost_corr: float = 0.5         # unter dieser Korrelation ist die Boardtextur sicher verloren (Dart), dazwischen unbekannt
    motion_roi_radius_mm: float = 260.0  # Board-Außenrand ca. 225 mm, mit Reserve für Zahlenring und Surround
    motion_roi_dilate_px: int = 30       # zusätzliche Reserve für herausragende Darts/Hände im Vollbild
    motion_background_sigma_px: float = 6.0  # Glättung der vorzeichenbehafteten Differenz im Viertelbild

    def __post_init__(self) -> None:
        if not math.isfinite(self.motion_roi_radius_mm) or self.motion_roi_radius_mm <= 0:
            raise ValueError("motion_roi_radius_mm muss endlich und > 0 sein")
        if type(self.motion_roi_dilate_px) is not int or self.motion_roi_dilate_px < 0:
            raise ValueError("motion_roi_dilate_px muss eine nichtnegative ganze Zahl sein")
        if not math.isfinite(self.motion_background_sigma_px) or self.motion_background_sigma_px <= 0:
            raise ValueError("motion_background_sigma_px muss endlich und > 0 sein")
