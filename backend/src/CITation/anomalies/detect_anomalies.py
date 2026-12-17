import logging

from .issues import IssueIds, make_issue, short_title

logger = logging.getLogger(__name__)


# Lowercase tokens that look like sentence terminators but aren't. The
# splitter consults this set when it sees a period; we don't try to be
# exhaustive, just to dodge the common scientific-writing offenders that
# tripped the previous naive splitter (e.g. citations next to "Fig.",
# "e.g.", or "et al.").
_SENTENCE_ABBREVIATIONS = frozenset(
    {
        "e.g",
        "i.e",
        "et al",
        "fig",
        "figs",
        "vs",
        "etc",
        "cf",
        "viz",
        "p",
        "pp",
        "vol",
        "no",
        "ed",
        "eds",
        "trans",
        "ref",
        "refs",
        "approx",
        "u.s",
        "u.k",
        "ph.d",
        "m.d",
        "mr",
        "mrs",
        "ms",
        "dr",
        "st",
        "ave",
        "no",
        "tab",
        "eq",
        "eqs",
        "sec",
        "ch",
    }
)


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Split text into sentences and return ``(start, end)`` spans into ``text``.

    Aware of the common scientific-writing abbreviations that the previous
    splitter mis-handled (``Fig.``, ``e.g.``, ``et al.``). Also avoids
    splitting after a single-letter capitalised token (initials) and inside
    bracketed citations like ``[1,2,3].`` followed by lowercase.
    """
    if not text:
        return []

    spans: list[tuple[int, int]] = []
    start = 0
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in ".!?":
            # Look backwards for the immediate preceding token (letters/dot)
            # to test against the abbreviation set.
            j = i - 1
            while j >= 0 and (text[j].isalpha() or text[j] == "."):
                j -= 1
            token = text[j + 1 : i].lower()

            # Look ahead past closing brackets/quotes for the gap and the
            # following character — a sentence break needs whitespace then
            # a capital letter (or end of string).
            k = i + 1
            while k < n and text[k] in ")]}\"'":
                k += 1
            gap_end = k
            while gap_end < n and text[gap_end].isspace():
                gap_end += 1
            next_char = text[gap_end] if gap_end < n else ""

            is_terminator = True
            if token in _SENTENCE_ABBREVIATIONS:
                is_terminator = False
            elif ch == "." and len(token) == 1 and token.isalpha():
                # Single-letter abbreviation / initial (e.g. "J. Smith").
                is_terminator = False
            elif gap_end == n:
                # End of text — record whatever's left as the final sentence.
                is_terminator = True
            elif next_char and not (next_char.isupper() or next_char.isdigit() or next_char in "[("):
                is_terminator = False

            if is_terminator:
                spans.append((start, k))
                start = gap_end
                i = gap_end
                continue
        i += 1

    if start < n:
        spans.append((start, n))
    return spans


def sentence_at_offset(text: str, offset: int) -> str:
    """Return the sentence in ``text`` that contains ``offset``.

    Never returns ``""`` for a non-empty ``text``: if the offset falls
    outside every detected sentence span (shouldn't happen with the
    splitter above, but defensively guarded) we fall back to a 200-char
    window around the offset.
    """
    if not text:
        return ""
    offset = max(0, min(offset, len(text)))
    for s, e in split_sentences(text):
        if s <= offset < e:
            return text[s:e].strip()
    # Fallback window.
    lo = max(0, offset - 100)
    hi = min(len(text), offset + 100)
    return text[lo:hi].strip()


def build_anchors_from_mention(mention: dict) -> list[dict]:
    """Convert a grobid mention record into per-marker anchor dicts.

    Each anchor is what the frontend's ``resolveAnomalyAnchor`` consumes:
    a page, a normalized marker bbox (when grobid had coords), the sentence
    that contains the marker, and the marker's visible label.

    When a mention has no ``occurrences`` (older shape from the
    markdown-fallback parser, which doesn't track marker positions), we
    fall back to a single anchor with no bbox so the frontend can still
    try sentence-fuzzy + ``[N]`` scan.
    """
    text = mention.get("text", "") or ""
    occurrences = mention.get("occurrences") or []

    if not occurrences:
        return [
            {
                "page": mention.get("page"),
                "marker_bbox": None,
                "page_width": None,
                "page_height": None,
                "ref_label": None,
                "sentence": text.strip(),
            }
        ]

    anchors: list[dict] = []
    for occ in occurrences:
        sentence = sentence_at_offset(text, occ.get("char_offset", 0))
        anchors.append(
            {
                "page": occ.get("page"),
                "marker_bbox": occ.get("marker_bbox"),
                "page_width": occ.get("page_width"),
                "page_height": occ.get("page_height"),
                "ref_label": occ.get("ref_label"),
                "sentence": sentence,
            }
        )
    return anchors


def mark_cited_issues(citations, authors, anomalous_data):
    """Set the ``has_issue`` flags the frontend shows, in place.

    Every citation gets ``id`` (its citation key) and ``has_issue`` (whether
    any anomaly in ``anomalous_data`` names it). Every author gets
    ``has_issue``: whether they wrote a flagged hop-1 reference.

    Where in the manuscript each issue is lives on the issue itself, in its
    ``anchors`` (see build_anchors_from_mention); the frontend boxes [N]
    markers from those.
    """
    flagged = {
        paper_key
        for issue in anomalous_data.get("identifiedIssue", [])
        for paper_key in issue.get("paper", [])
    }
    flagged_authors = set()
    for citation_key, citation in citations.items():
        citation["id"] = citation_key
        citation["has_issue"] = citation_key in flagged
        if citation["has_issue"] and citation.get("hop") == 1:
            flagged_authors.update(citation.get("author", []))

    for author in authors:
        author["has_issue"] = author["id"] in flagged_authors


def generate_anomalous_json(enriched_papers, issue_ids):
    """One "low relevancy" issue per mention scored 1-3 (0 means a bare
    reference list entry, not a weak citation).

    Returns {"identifiedIssue": [issue]}.
    """

    anomalous_issues = []

    for paper in enriched_papers.values():
        citation_key = paper.get("citation_key", "unknown")

        for mention in paper.get("reference_mentions", []):
            relevance_score = mention.get("relevance_score", None)

            # Identify low relevancy citations (score 1, 2, or 3, but not 0)
            if relevance_score is not None and 0 < relevance_score <= 3:
                final_explanation = (
                    mention.get("assessment") or ""
                ).strip() or "No explanation provided."

                anomalous_issues.append(
                    make_issue(
                        issue_ids.next(),
                        "lowRelevancy",
                        "Low Relevancy",
                        final_explanation,
                        options={"citationRing": False, "selfCitation": False},
                        paper=[citation_key],
                        anchors=build_anchors_from_mention(mention),
                    )
                )

    anomalous_json = {"identifiedIssue": anomalous_issues}
    return anomalous_json


def ring_members(citation, rings, manuscript_authors):
    """The authors that make a reference a self-citation or part of a ring.

    Returns (self_ids, ring_ids): its authors who are also authors of the
    manuscript, and its authors who cite the manuscript authors' work back
    (see author_sus.find_citation_rings). Both are empty for most references.
    """
    authors = citation.get("author", [])
    self_ids = [a for a in authors if a in manuscript_authors]
    ring_ids = [a for a in authors if a in rings and a not in manuscript_authors]
    return self_ids, ring_ids


def update_ring_options(anomalous_data, citations, rings, manuscript_authors):
    """Set the selfCitation / citationRing options on existing issues whose
    reference is a self-citation or in a ring (see ring_members).
    Updates ``anomalous_data`` in place and returns it.
    """
    for issue in anomalous_data["identifiedIssue"]:
        options = issue["category"]["options"]
        for cited_paper_id in issue["paper"]:
            citation = citations.get(cited_paper_id)
            if citation is None:
                logger.warning("Citation %s not found. Skipping.", cited_paper_id)
                continue
            self_ids, ring_ids = ring_members(citation, rings, manuscript_authors)
            if self_ids:
                options["selfCitation"] = True
            if ring_ids:
                options["citationRing"] = True
    return anomalous_data


def _name_list(author_ids, names, counts=None):
    """Authors' names joined with commas, each followed by "(N times)" when
    ``counts`` is given."""
    parts = []
    for author_id in author_ids:
        name = names.get(author_id) or author_id
        parts.append(f"{name} ({counts[author_id]} times)" if counts else name)
    return ", ".join(parts)


def generate_ring_anomalies(
    citations,
    enriched_papers,
    flagged_citation_keys,
    issue_ids,
    rings,
    manuscript_authors,
    author_names=None,
):
    """One issue per hop-1 reference that is a self-citation or in a citation
    ring (see ring_members) and has no issue yet.

    ``author_names`` maps author ids to the names the explanation shows.
    """
    author_names = author_names or {}
    anomalous_issues = []

    # Build a lookup from citation_key to enriched paper data
    citation_key_to_paper = {}
    for paper in enriched_papers.values():
        ck = paper.get("citation_key")
        if ck:
            citation_key_to_paper[ck] = paper

    for citation_key, citation in citations.items():
        hop = citation.get("hop")
        if hop != 1:
            continue

        # Skip if already has an anomaly
        if citation_key in flagged_citation_keys:
            continue

        self_ids, ring_ids = ring_members(citation, rings, manuscript_authors)
        is_self_citation = bool(self_ids)
        is_citation_ring = bool(ring_ids)

        if is_self_citation or is_citation_ring:
            # Build anchors from every paragraph that mentions this citation,
            # so a self-citation that's referenced from three different
            # paragraphs lights up all three markers, not just the first.
            anchors: list[dict] = []
            paper = citation_key_to_paper.get(citation_key)
            if paper:
                for mention in paper.get("reference_mentions", []) or []:
                    anchors.extend(build_anchors_from_mention(mention))

            cite_number = citation.get("cite_number", "?")
            title = short_title(citation.get("title"))
            if is_self_citation and is_citation_ring:
                kind = "Self-citation and citation ring"
            elif is_self_citation:
                kind = "Self-citation"
            else:
                kind = "Citation ring"
            lines = [f"[{cite_number}] {kind} (hop-{hop} reference)."]
            if is_self_citation:
                lines.append(
                    "Manuscript authors on this reference: "
                    f"{_name_list(self_ids, author_names)}."
                )
            if is_citation_ring:
                lines += [
                    "The manuscript cites this paper, and its authors have cited "
                    "the manuscript authors' work: "
                    f"{_name_list(ring_ids, author_names, rings)}.",
                    "Counted among the references and the papers they cite, "
                    "leaving out citations between papers that share an author.",
                ]
            lines.append(f'Title: "{title}"')

            anomalous_issues.append(
                make_issue(
                    issue_ids.next(),
                    "selfCitation" if is_self_citation else "citationRing",
                    "Self Citation" if is_self_citation else "Citation Ring",
                    "\n".join(lines),
                    options={
                        "citationRing": is_citation_ring,
                        "selfCitation": is_self_citation,
                    },
                    paper=[citation_key],
                    anchors=anchors,
                )
            )

    return anomalous_issues


def generate_unreferenced_anomalies(enriched_papers, issue_ids):
    """
    Flag references that appear in the bibliography but are never cited in the
    body of the manuscript (i.e. no reference_mentions). Returns a list of
    issues with category "unreferenced".
    """
    anomalous_issues = []

    for paper in enriched_papers.values():
        citation_key = paper.get("citation_key")
        if not citation_key:
            continue
        mentions = paper.get("reference_mentions", []) or []
        if mentions:
            continue

        explanation = (
            f"[{paper.get('cite_number', '?')}] Unreferenced bibliography entry.\n"
            f"This reference is listed in the bibliography but never cited in the body of the manuscript.\n"
            f'Title: "{short_title(paper.get("title"))}"'
        )
        anomalous_issues.append(
            make_issue(
                issue_ids.next(),
                "unreferenced",
                "Unreferenced",
                explanation,
                options={
                    "citationRing": False,
                    "selfCitation": False,
                    "unreferenced": True,
                },
                paper=[citation_key],
            )
        )

    return anomalous_issues


def find_anomalies(enriched, rings, citations, issue_ids=None, authors=()):
    """All citation issues: low relevance, then self-citations and citation
    rings not already flagged, then unreferenced entries not already flagged.

    ``rings`` maps reference authors who cite the manuscript authors' work
    back to how often (see author_sus.find_citation_rings). ``authors`` (the
    author entities) supplies the names in explanations. Pass ``issue_ids`` to
    share id numbering with other checks run after this one (e.g. the
    statistical checks).
    """
    issue_ids = issue_ids or IssueIds()
    author_names = {a["id"]: a.get("standardized_name") for a in authors}
    # Only manuscript (hop-0) authors count as "self" for self-citation.
    manuscript_authors = {
        author_id
        for c in citations.values()
        if c.get("hop") == 0
        for author_id in c.get("author", [])
    }

    anomalous_data = generate_anomalous_json(enriched, issue_ids)
    update_ring_options(anomalous_data, citations, rings, manuscript_authors)

    def flagged_citation_keys():
        return {
            paper_key
            for issue in anomalous_data["identifiedIssue"]
            for paper_key in issue.get("paper", [])
        }

    ring_anomalies = generate_ring_anomalies(
        citations,
        enriched,
        flagged_citation_keys(),
        issue_ids,
        rings,
        manuscript_authors,
        author_names,
    )
    anomalous_data["identifiedIssue"].extend(ring_anomalies)

    # Skip papers that already have an anomaly so we don't double-flag.
    flagged = flagged_citation_keys()
    remaining_enriched = {
        ref_id: paper
        for ref_id, paper in enriched.items()
        if paper.get("citation_key") not in flagged
    }
    unreferenced = generate_unreferenced_anomalies(remaining_enriched, issue_ids)
    anomalous_data["identifiedIssue"].extend(unreferenced)

    return anomalous_data
