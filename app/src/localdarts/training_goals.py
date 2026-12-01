"""Ergebniskennzahlen und Zielgrenzen je Trainingsmodus."""

# Je Modus steht das Hauptergebnis zuerst. Grenzen gelten über alle
# erlaubten Einstellungen des jeweiligen Modus hinweg.
_AVERAGE = (0, 180, 0.01)
_RATE = (0, 100, 0.01)
TRAINING_METRICS = {
    "count-up-v1": {"average": _AVERAGE},
    "around-the-clock-v1": {"targets": (0, 21, 1)},
    "bobs-27-v1": {"points": (-49, 1437, 1)},
    "segment-training-v1": {"points": (0, 297, 1), "hit_rate": _RATE},
    "round-the-world-v1": {"points": (0, 186, 1)},
    "checkout-121-v1": {"best": (0, 170, 1), "success_rate": _RATE},
    "random-checkout-v1": {"success_rate": _RATE},
    "finish-170-v1": {"success_rate": _RATE},
    "catch-40-v1": {"points": (0, 120, 1), "success_rate": _RATE},
    "highscore-v1": {"points": (0, 5400, 1), "average": _AVERAGE},
    "target-training-v1": {"points": (0, 6138, 1)},
    "checkout-training-v1": {"success_rate": _RATE},
}
