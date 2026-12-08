"""Images qu'on peut associer au nom d'un élève (choisies par l'admin). Ce sont des emojis : leur dessin varie un peu
d'un appareil à l'autre."""
DEFAULT = "👋"

AVATARS = {
    "👋": "Main", "🤗": "Câlin", "😀": "Sourire", "😎": "Lunettes", "🤓": "Studieux", "🥳": "Fête",
    "🏒": "Hockey", "⚽": "Soccer", "🏀": "Basketball", "⚾": "Baseball", "🎾": "Tennis", "⛷️": "Ski",
    "⛸️": "Patin", "🏊": "Natation", "🚴": "Vélo", "🥋": "Arts martiaux",
    "🐱": "Chat", "🐶": "Chien", "🦊": "Renard", "🐼": "Panda", "🦄": "Licorne", "🐢": "Tortue",
    "🚀": "Fusée", "⭐": "Étoile", "🌈": "Arc-en-ciel", "🎨": "Dessin", "🎵": "Musique", "🎮": "Jeux",
}


def of(user) -> str:
    value = user["avatar"] if "avatar" in user.keys() else None
    return value if value in AVATARS else DEFAULT


def label(emoji: str) -> str:
    return f"{emoji} {AVATARS[emoji]}"
