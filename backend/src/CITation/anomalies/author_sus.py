import logging
from collections import defaultdict

from ..data.utils import get_citation_keys

logger = logging.getLogger(__name__)

# How often a cited author must cite the manuscript authors' work back before
# the two count as citing each other. Being cited once by someone you cite is
# ordinary in a small field.
MIN_CITATIONS_BACK = 2


def find_citation_rings(citations):
    """Authors of the manuscript's references who cite the manuscript
    authors' own work back.

    The manuscript cites the authors of every reference, so a ring needs
    citations in the other direction too. A citation counts when a paper with
    none of the manuscript's authors cites a paper by one of them, and the two
    papers share no author: a team citing its own earlier papers is
    self-citation, not a ring. Only the papers in ``citations`` are seen (the
    references and the papers they cite), so counts are a lower bound.

    Returns {author id: number of citations back} for authors of hop-1
    references with at least MIN_CITATIONS_BACK.
    """
    manuscript_authors = {
        author_id
        for c in citations.values()
        if c.get("hop") == 0
        for author_id in c.get("author", [])
    }
    citing_back = defaultdict(set)  # author -> {(citing key, cited key)}
    for citing_key, citing in citations.items():
        citing_authors = set(citing.get("author", []))
        if citing.get("hop") == 0 or citing_authors & manuscript_authors:
            continue
        for cited_key in set(get_citation_keys(citing)):
            cited_authors = set(citations.get(cited_key, {}).get("author", []))
            if cited_authors & manuscript_authors and not (
                cited_authors & citing_authors
            ):
                for author_id in citing_authors:
                    citing_back[author_id].add((citing_key, cited_key))

    reference_authors = {
        author_id
        for c in citations.values()
        if c.get("hop") == 1
        for author_id in c.get("author", [])
    }
    rings = {
        author_id: len(pairs)
        for author_id, pairs in citing_back.items()
        if author_id in reference_authors and len(pairs) >= MIN_CITATIONS_BACK
    }
    logger.debug("Reference authors citing the manuscript authors back: %s", rings)
    return rings
