"""PK-05 Schwellen der Erkennung (Teil a). Alle Zahlen sind benannt und änderbar."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DetectionConfig:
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
    sicher_spread_mm: float = 3.0        # SICHER: alle Kameras innerhalb dieser Entfernung von der Position
    sicher_min_cameras: int = 3          # SICHER braucht so viele Kameras mit gefundener Achse
    sat_high: int = 253                  # Pixel mit allen Kanälen >= sat_high gelten als gesättigt
    sat_low: int = 4                     # Pixel mit allen Kanälen <= sat_low gelten als abgedunkelt
    sat_fraction: float = 0.2            # ab diesem Anteil gesättigter Kandidatenpixel ist die Texturprüfung unbekannt
    const_after_std: float = 1.0         # Nachherwerte mit kleinerer Streuung gelten als konstant (Textur unbekannt)
    light_lost_corr: float = 0.5         # unter dieser Korrelation ist die Boardtextur sicher verloren (Dart), dazwischen unbekannt
