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
    min_wire_margin_mm: float = 1.0   # Mindestabstand zum Draht für SICHER (zusätzlich zu spread_mm)
