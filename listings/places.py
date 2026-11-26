"""The 24 Tunisian governorates, used for listing location and catalogue filters."""

GOVERNORATES = [
    'Ariana', 'Béja', 'Ben Arous', 'Bizerte', 'Gabès', 'Gafsa', 'Jendouba', 'Kairouan',
    'Kasserine', 'Kébili', 'Le Kef', 'Mahdia', 'La Manouba', 'Médenine', 'Monastir', 'Nabeul',
    'Sfax', 'Sidi Bouzid', 'Siliana', 'Sousse', 'Tataouine', 'Tozeur', 'Tunis', 'Zaghouan',
]
GOVERNORATE_CHOICES = [(g, g) for g in GOVERNORATES]


def closest_governorate(city: str) -> str:
    """Map a free-text city to a governorate when it matches, else Gafsa (pilot)."""
    folded = (city or '').strip().casefold()
    for g in GOVERNORATES:
        if g.casefold() == folded:
            return g
    return 'Gafsa'
