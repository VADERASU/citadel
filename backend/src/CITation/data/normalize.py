"""Normalized keys for matching identifiers and names across sources."""

import re
import unicodedata
from typing import NamedTuple

# Letters that NFKD doesn't split into a base letter plus an accent.
_UNSPLIT_LETTERS = str.maketrans(
    {"ı": "i", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D",
     "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE"}
)
_NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}

_DOI_PREFIXES = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
    "doi:",
)


def normalize_doi(doi):
    """'https://doi.org/10.1/ABC', 'doi:10.1/abc' and '10.1/abc' -> '10.1/abc'.

    DOIs are case-insensitive, so the key is lowercase.
    """
    if not doi:
        return None
    doi = doi.strip().lower()
    for prefix in _DOI_PREFIXES:
        doi = doi.removeprefix(prefix)
    return doi or None


def normalize_orcid(orcid):
    """'https://orcid.org/0000-0002-1825-0097' and '0000-0002-1825-0097' -> same key."""
    if not orcid:
        return None
    return orcid.strip().rstrip("/").rsplit("/", 1)[-1].upper() or None


def normalize_year(year):
    """2016, '2016', ' 2016 ', '2016a' and '2016-03-01' -> 2016; None, '', 'n.d.' -> None.

    S2 and OpenAlex give years as ints, the PDF parse as strings; the frontend
    groups citations by year, so every year is an int or None.
    """
    if year is None or isinstance(year, bool):
        return None
    match = re.match(r"\s*(\d{4})(?!\d)", str(year))
    return int(match.group(1)) if match else None


def normalize_name(name):
    """Case/whitespace-insensitive key for name matching."""
    return " ".join(name.split()).casefold() if name else None


def fold(text):
    """Text without case, accents or punctuation, for comparing loosely.

    'Uzabacı' and 'UZABACI' -> 'uzabaci'; 'Thinking, Fast and Slow' ->
    'thinking fast and slow'; 'Smith-Renner' -> 'smith renner'.
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", str(text).translate(_UNSPLIT_LETTERS))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[\W_]+", " ", text).split())


class PersonName(NamedTuple):
    given: list[str]  # given names and initials, in order
    surname: str
    surname_keys: frozenset[str]  # the surname and, if hyphenated, its parts


def name_parts(name):
    """A person's name split into given names and surname, folded.

    'Rahul K. Arora' -> (['rahul', 'k'], 'arora', {'arora'}), and 'Arora,
    Rahul K.' is read the same way. A hyphenated word counts as one name
    ('Ling-Xi' -> 'lingxi'), and a hyphenated surname also keys on its parts,
    so 'Smith-Renner' can match 'Smith'.
    """
    empty = PersonName([], "", frozenset())
    if not name:
        return empty
    if name.count(",") == 1:
        surname, given = name.split(",")
        name = f"{given} {surname}"
    words = [fold(word).split() for word in name.split()]
    words = [parts for parts in words if parts]
    while len(words) > 1 and "".join(words[-1]) in _NAME_SUFFIXES:
        words.pop()
    if not words:
        return empty
    *given, surname = words
    keys = {"".join(surname)} | {part for part in surname if len(part) > 1}
    return PersonName(["".join(parts) for parts in given], "".join(surname), frozenset(keys))
