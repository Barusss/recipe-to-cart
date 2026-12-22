"""Ingredient types, parsing, and normalization rules."""
import re
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Ingredient:
    name: str
    amount: Fraction | None = None
    unit: str = ""
    note: str = ""


NAME_ALIASES = {
    "муки": "мука",
    "творога": "творог",
    "манной крупы": "манная крупа",
    "слив. масла": "сливочное масло",
    "слив. масло": "сливочное масло",
    "лук красный": "красный лук",
    "горошек зеленый": "зеленый горошек",
    "масло сливочное": "сливочное масло",
    "масло растительное": "растительное масло",
    "свеклы": "свекла",
    "кефира": "кефир",
    "мука пшеничная": "пшеничная мука",
    "пшеничной муки": "пшеничная мука",
    "сахара": "сахар",
    "соли": "соль",
    "молока": "молоко",
    "воды": "вода",
    "яйца": "яйцо",
    "яиц": "яйцо",
    "куриные яйца": "куриное яйцо",
    "куриных яиц": "куриное яйцо",
    "картофеля": "картофель",
    "лука": "лук",
    "сливочного масла": "сливочное масло",
    "растительного масла": "растительное масло",
    "репчатого лука": "репчатый лук",
    "лук репчатый": "репчатый лук",
    "моркови": "морковь",
    "чеснока": "чеснок",
    "помидора": "помидор",
    "помидоры": "помидор",
    "помидоров": "помидор",
    "томаты": "помидор",
    "томата": "помидор",
    "томатов": "помидор",
    "огурца": "огурец",
    "огурцы": "огурец",
    "огурцов": "огурец",
    "яблока": "яблоко",
    "яблоки": "яблоко",
    "яблок": "яблоко",
    "лимона": "лимон",
    "лимоны": "лимон",
    "лимонов": "лимон",
    "банана": "банан",
    "бананы": "банан",
    "бананов": "банан",
}

# Each alias maps to a canonical unit and its conversion factor.
UNITS = {}
for aliases, unit, factor in (
    (("г", "гр", "грамм", "граммов", "грамма", "g"), "г", 1),
    (("кг", "килограмм", "килограмма", "килограммов", "kg"), "г", 1000),
    (("мг", "mg", "миллиграмм", "миллиграмма", "миллиграммов"), "г", Fraction(1, 1000)),
    (("lb", "lbs", "pound", "pounds"), "г", Fraction("453.59237")),
    (("oz", "ounce", "ounces"), "г", Fraction("28.349523125")),
    (("clove", "cloves", "зубчик", "зубчика", "зубчиков"), "зубчик", 1),
    (("leaf", "leaves", "лист", "листа", "листьев"), "лист", 1),
    (("мл", "ml", "миллилитр", "миллилитров", "миллилитра"), "мл", 1),
    (("л", "l", "литр", "литра", "литров"), "мл", 1000),
    (("щепотка", "щепотки", "щепоток", "pinch"), "щепотка", 1),
    (("веточка", "веточки", "веточек", "sprig"), "веточка", 1),
    (("ломтик", "ломтика", "ломтиков", "slice"), "ломтик", 1),
    (("чашка", "чашки", "чашек"), "чашка", 1),
    (("шт", "штука", "штуки", "штук", "pcs", "piece"), "шт", 1),
    (("ст. л.", "ст. ложки", "ст. ложка", "ст л", "ст.л.", "ст.л", "столовая ложка",
      "столовые ложки", "столовых ложек", "tbsp"), "ст. л.", 1),
    (("ч. л.", "ч. ложки", "ч. ложка", "чайной ложки", "ч л", "ч.л.", "ч.л", "чайная ложка",
      "чайные ложки", "чайных ложек", "tsp"), "ч. л.", 1),
):
    for alias in aliases:
        UNITS[alias.rstrip(".")] = (unit, Fraction(factor))

VULGAR = {"¼": "1/4", "½": "1/2", "¾": "3/4", "⅓": "1/3",
          "⅔": "2/3", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8"}
NUMBER = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)"
UNIT = "|".join(re.escape(key) + r"\.?" for key in
                sorted(UNITS, key=len, reverse=True))
PREFIX = re.compile(
    rf"^(?P<amount>{NUMBER})\s*(?P<unit>{UNIT})(?:\s+|$)(?P<name>.*)$"
)
SUFFIX = re.compile(
    rf"^(?P<name>.+?)(?:\s*[:–—]\s*|\s+(?:-\s+)?)(?P<amount>{NUMBER})\s*(?P<unit>{UNIT})$"
)
COUNT = re.compile(rf"^(?P<amount>{NUMBER})\s+(?P<name>.+)$")
COUNT_SUFFIX = re.compile(
    rf"^(?P<name>.+?)(?:\s*[:–—]\s*|\s+-\s+)(?P<amount>{NUMBER})$"
)
COUNTABLE_NAMES = {
    "яйцо", "куриное яйцо", "картофель", "лук", "репчатый лук",
    "лимон", "яблоко", "банан", "помидор", "огурец", "морковь",
}
UNKNOWN = re.compile(r"\b(по вкусу|по необходимости|по желанию)\b")


def clean(text: str) -> str:
    return " ".join(text.lower().replace("ё", "е").split())


def normalize_name(name: str) -> str:
    name = clean(name).strip(" ,;:-–—")
    return NAME_ALIASES.get(name, name)


def normalize_ingredient(item: Ingredient) -> Ingredient:
    """Convert compatible mass/volume units to grams/millilitres."""
    name = normalize_name(item.name)
    if not name:
        raise ValueError("Ingredient name is empty")
    unit = clean(item.unit).rstrip(".")
    unit, factor = UNITS.get(unit, (unit, Fraction(1)))
    amount = item.amount
    if amount is not None:
        amount = Fraction(amount) * factor
        if amount <= 0:
            raise ValueError("Ingredient amount must be positive")
    return Ingredient(name, amount, unit, item.note)


def parse_number(value: str) -> Fraction:
    parts = value.replace(",", ".").split()
    return sum((Fraction(part) for part in parts), Fraction(0))


def parse_ingredient(line: str) -> Ingredient:
    """Keep unrecognized quantities as text; never invent an amount."""
    text = clean(line)
    if not text:
        raise ValueError("Ingredient line is empty")
    for symbol, value in VULGAR.items():
        text = text.replace(symbol, " " + value)
    text = " ".join(text.split())
    if re.search(r"\d\s*[-–—]\s*\d", text):
        return Ingredient(normalize_name(line), note=line)
    unknown = UNKNOWN.search(text)
    if unknown:
        name = normalize_name(text[:unknown.start()].rstrip(" (—–-:"))
        if name and not any(char.isdigit() for char in name):
            return Ingredient(name, note=line)
        return Ingredient(normalize_name(line), note=line)
    # A trailing clarification is retained separately, not silently discarded.
    note = ""
    if trailing := re.fullmatch(r"(.+?)\s+\(([^()]+)\)", text):
        candidate = trailing[1]
        if PREFIX.fullmatch(candidate) or SUFFIX.fullmatch(candidate):
            text, note = candidate, trailing[2]
    match = PREFIX.fullmatch(text) or SUFFIX.fullmatch(text)
    if match is None:
        match = COUNT.fullmatch(text) or COUNT_SUFFIX.fullmatch(text)
        if match is not None:
            # Infer pieces only for a small explicit list of countable foods.
            if normalize_name(match["name"]) not in COUNTABLE_NAMES:
                match = None
    if match is not None and match["name"]:
        try:
            return normalize_ingredient(Ingredient(
                match["name"], parse_number(match["amount"]),
                match.groupdict().get("unit", "шт"), note,
            ))
        except (ValueError, ZeroDivisionError):
            pass
    return Ingredient(normalize_name(line), note=line)
