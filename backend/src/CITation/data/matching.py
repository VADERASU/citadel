"""Whether records from different sources name the same work or person, when
no shared identifier (DOI, ORCID, S2 id) settles it."""

import re
from collections import defaultdict
from difflib import SequenceMatcher

from .normalize import fold, name_parts, normalize_doi


def _year(value):
    try:
        return int(str(value).strip()[:4])
    except (TypeError, ValueError):
        return None


def _authors_overlap(ref_names, names):
    """Whether at least half the authors both lists can share do, by surname.

    Surnames are looked up among all the words of the reference's names, not
    its parsed surnames: the PDF parse can put a surname with the wrong first
    name ('Rahul K. Arora, Allen S. Detsky' -> 'K Rahul', 'Allen Arora', ...),
    but the words themselves are all there.
    """
    words = set().union(*(fold(name).split() for name in ref_names))
    hits = sum(1 for name in names if name_parts(name).surname_keys & words)
    shared = min(len(ref_names), len(names))  # either list may be cut short
    return hits >= max(1, (shared + 1) // 2)


def is_same_work(ref, title, authors, year):
    """Whether a title-search hit is the work a parsed reference describes.

    ``ref`` is a parsed reference ({title, authors, year}); ``title``,
    ``authors`` (names) and ``year`` describe the hit. A title search returns
    its closest title even when the work itself isn't indexed, so a generic
    title ('The peer review process') can come back as another paper with the
    same title.

    The hit's title must nearly match the reference's, or contain it whole
    (Nature's 'Scientific method: Statistical errors' for 'Statistical
    errors'), and at least half the authors must match (_authors_overlap).
    When either side lists no authors, the titles must nearly match and the
    years, if both are known, may differ by at most one.
    """
    ref_title, hit_title = fold(ref.get("title")), fold(title)
    if not (ref_title and hit_title):
        return False
    close = SequenceMatcher(None, ref_title, hit_title).ratio() >= 0.9
    shorter, longer = sorted((ref_title, hit_title), key=len)
    contained = f" {shorter} " in f" {longer} "

    ref_authors = [name for name in ref.get("authors") or [] if name]
    authors = [name for name in authors or [] if name]
    if ref_authors and authors:
        return (close or contained) and _authors_overlap(ref_authors, authors)

    ref_year, hit_year = _year(ref.get("year")), _year(year)
    return close and (
        ref_year is None or hit_year is None or abs(ref_year - hit_year) <= 1
    )


def ids_printed(ref):
    """Whether the reference's DOI and arXiv id, if any, are in its raw text.

    One that isn't came from GROBID's CrossRef lookup or the LLM parse, not
    from the PDF, and can belong to another work. True when there is no raw
    text to check against.
    """
    raw = ref.get("raw_reference")
    if not raw:
        return True
    raw = re.sub(r"\s+", "", raw).lower()  # PDF text can break a DOI over lines
    doi = normalize_doi(ref.get("doi"))
    arxiv_id = (ref.get("arxiv_id") or "").strip().lower()
    return (not doi or doi in raw) and (not arxiv_id or arxiv_id in raw)


def _name_score(a, b):
    """How well two name_parts() agree: 0 (not the same person) to 4."""
    if not a.surname_keys & b.surname_keys:
        return 0
    if not (a.given and b.given):
        return 1  # 'Massey' and 'Cade Massey'
    if "".join(a.given) == "".join(b.given):
        return 4  # 'Ling Xi Gong' and 'Ling-Xi Gong'
    if a.given[0] == b.given[0]:
        return 3  # 'Daniel Weld' and 'Daniel S. Weld'
    if a.given[0][0] == b.given[0][0]:
        return 2  # 'R. Arora' and 'Rohit Arora'
    return 0


def _initial_agrees(a, b):
    """'r' agrees with 'rohit', 'rohit' with 'rohit', 'rohit' not with 'rahul'."""
    return a == b or (len(a) == 1 and b[0] == a) or (len(b) == 1 and a[0] == b)


def can_be_one_person(name_a, name_b):
    """Whether two names, from different papers, can be one person's.

    Stricter than align_names, which pairs names within one paper's author
    list: the whole surname must be the same, both names must give a first
    name or initial, the first names must agree ('R.' and 'Rohit', or 'Rohit'
    and 'Rohit', not 'Rohit' and 'Rahul'), and so must the second ones when
    both give one ('David B. Allison' and 'David R. Allison' are two people).
    This only rules people out: 'R. Arora' can be Rohit or Rahul.
    """
    a, b = name_parts(name_a), name_parts(name_b)
    if not (a.surname and a.surname == b.surname and a.given and b.given):
        return False
    if "".join(a.given) == "".join(b.given):
        return True  # 'Ling Xi' and 'Ling-Xi'
    if not _initial_agrees(a.given[0], b.given[0]):
        return False
    if len(a.given) > 1 and len(b.given) > 1:
        return a.given[1][0] == b.given[1][0]
    return True


def align_names(names_a, names_b):
    """Pair up the names in two author lists of one paper that name the same person.

    Returns {index in names_a: index in names_b}; names that match nothing
    are left out, and each name is paired at most once. Best matches are
    paired first (full name, then the first given name, then the first
    initial, then the surname alone), so with two authors called Arora,
    'Rohit Arora' takes 'Rohit Arora' before an 'R. Arora' can. Ties go to
    the pair whose positions in the lists are closest.
    """
    parts_b = [name_parts(name) for name in names_b]
    by_surname = defaultdict(set)  # only names sharing a surname can match
    for j, name in enumerate(parts_b):
        for key in name.surname_keys:
            by_surname[key].add(j)

    candidates = []
    for i, a in enumerate(map(name_parts, names_a)):
        for j in set().union(*(by_surname[key] for key in a.surname_keys)):
            if score := _name_score(a, parts_b[j]):
                candidates.append((-score, abs(i - j), i, j))
    candidates.sort()
    pairs, taken = {}, set()
    for _, _, i, j in candidates:
        if i not in pairs and j not in taken:
            pairs[i] = j
            taken.add(j)
    return pairs
