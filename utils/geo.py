"""Countries of check-host.net nodes, in the words the owner reads."""

from utils.i18n import t

# check-host node country → words on the site card
NODE_NAMES = {
    "ru": "из России", "ua": "из Украины", "kz": "из Казахстана", "de": "из Германии",
    "nl": "из Нидерландов", "fr": "из Франции", "uk": "из Британии", "us": "из США",
    "pl": "из Польши", "tr": "из Турции", "br": "из Бразилии", "jp": "из Японии",
    "in": "из Индии", "il": "из Израиля", "ch": "из Швейцарии", "fi": "из Финляндии",
    "it": "из Италии", "cz": "из Чехии", "es": "из Испании", "pt": "из Португалии",
    "bg": "из Болгарии", "hk": "из Гонконга", "md": "из Молдовы", "rs": "из Сербии",
    "se": "из Швеции", "lt": "из Литвы", "ir": "из Ирана", "hu": "из Венгрии",
}


def node_name(node_key: str) -> str:
    return t(NODE_NAMES.get(node_key[:2].lower(), "снаружи"))


def region_words(country: str) -> str:
    """«из России» for a check-host country code; a country without words
    of its own is named by its code."""
    name = NODE_NAMES.get(country[:2].lower())
    return t(name) if name else t("из страны {code}").format(code=country[:2].upper())
