"""Lokale Avatar-Auswahl für Profilverwaltung und Spielerkarten."""

AVATARS = (
    ("target", "Zielscheibe", "🎯"),
    ("star", "Stern", "⭐"),
    ("bolt", "Blitz", "⚡"),
    ("fire", "Flamme", "🔥"),
    ("moon", "Mond", "🌙"),
    ("sun", "Sonne", "☀️"),
    ("leaf", "Blatt", "🍃"),
    ("diamond", "Diamant", "💎"),
    ("crown", "Krone", "👑"),
    ("rocket", "Rakete", "🚀"),
    ("anchor", "Anker", "⚓"),
    ("clover", "Kleeblatt", "🍀"),
)
DEFAULT_AVATAR = AVATARS[0][0]
AVATAR_KEYS = frozenset(key for key, _, _ in AVATARS)
