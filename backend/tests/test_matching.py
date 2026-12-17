"""Matching title-search hits to references and PDF author names to API authors.

The cases are taken from a real run, where they went wrong.
"""

import pytest

from CITation.data.matching import align_names, can_be_one_person, ids_printed, is_same_work
from CITation.data.normalize import fold, name_parts
from CITation.data.raw_ref_to_json import PaperProcessor


@pytest.mark.parametrize(
    "a, b",
    [
        ("Rahul K. Arora", "Arora, Rahul K."),
        ("Ender Uzabacı", "ENDER UZABACI"),
        ("Małgorzata A Gazda", "Malgorzata A. Gazda"),
        ("David B. Allison Jr.", "David B. Allison"),
    ],
)
def test_name_parts_reads_forms_of_one_name_alike(a, b):
    assert name_parts(a) == name_parts(b)


def test_name_parts_keys_hyphenated_surnames_on_their_parts():
    assert name_parts("Alison Smith-Renner").surname_keys >= {"smith", "renner"}
    # A full-name match, preferred to an initial.
    assert align_names(["Ling-Xi Gong"], ["L. Gong", "Ling Xi Gong"]) == {0: 1}


def test_fold():
    assert fold("Thinking, Fast and Slow") == "thinking fast and slow"
    assert fold(None) == ""


@pytest.mark.parametrize(
    "ref, title, authors, year",
    [
        # A review of the book, by other people.
        (
            {"title": "Thinking Fast and Slow", "authors": ["Daniel Kahneman"], "year": "2011"},
            "Thinking, Fast and Slow",
            ["S. O'Donohoe", "Adam Ferrier"],
            2012,
        ),
        # Another paper with the same generic title.
        (
            {"title": "The peer-review process", "authors": ["Fytton Rowland"], "year": "2002"},
            "The Peer Review Process",
            ["L. D. Willis"],
            2024,
        ),
        (
            {"title": "The peer review process", "authors": ["Dmitry Tumin", "Joseph Drew Tobias"]},
            "Navigating the Peer Review Process.",
            ["B. Zehnbauer", "Emily H. Essex", "Chhavi Chauhan"],
            2018,
        ),
        # No authors to compare: the title and year decide.
        ({"title": "Shahid v. Esaam", "authors": [], "year": "2025"},
         "State of Georgia v. Damani", [], 2011),
        ({"title": "Peer review", "authors": [], "year": "2025"}, "Peer Review", [], 2011),
    ],
)
def test_is_same_work_rejects_other_works(ref, title, authors, year):
    assert not is_same_work(ref, title, authors, year)


@pytest.mark.parametrize(
    "ref, title, authors, year",
    [
        # The parse shifted the names, but the surnames are all in it.
        (
            {
                "title": "Algorithm aversion: people erroneously avoid algorithms after seeing them err",
                "authors": ["J Berkeley", "Joseph P Dietvorst", "Cade Simmons", "Massey"],
                "year": "2015",
            },
            "Algorithm aversion: people erroneously avoid algorithms after seeing them err.",
            ["Berkeley J. Dietvorst", "J. Simmons", "Cade Massey"],
            2015,
        ),
        # The indexed title adds a prefix.
        (
            {"title": "Statistical errors", "authors": ["Regina Nuzzo"], "year": "2014"},
            "Scientific method: Statistical errors",
            ["Regina Nuzzo"],
            2014,
        ),
        # The bibliography lists ten authors and "et al.", the index all of them.
        (
            {"title": "A paper", "authors": [f"Author{i} Surname{i}" for i in range(10)]},
            "A Paper",
            [f"A. Surname{i}" for i in range(40)],
            None,
        ),
        # A preprint year in the bibliography.
        ({"title": "Peer review", "authors": [], "year": "2024"}, "Peer Review", [], 2025),
    ],
)
def test_is_same_work_accepts_the_work(ref, title, authors, year):
    assert is_same_work(ref, title, authors, year)


def test_align_names_pairs_by_name_not_position():
    # GROBID's parse of "Lina Ghosn, Rahul K. Arora, Allen S. Detsky, Michael Noetel".
    parsed = ["Rohit Arora", "Lina Ghosn", "K Rahul", "Allen S Arora", "Michael Detsky", "David Noetel"]
    api = ["Rohit Arora", "L. Ghosn", "R. Arora", "A. Detsky", "M. Noetel"]

    pairs = align_names(api, parsed)

    assert {api[i]: parsed[j] for i, j in pairs.items()} == {
        "Rohit Arora": "Rohit Arora",
        "L. Ghosn": "Lina Ghosn",
        # Nothing in the parse is Rahul Arora, Allen Detsky or Michael Noetel.
    }


def test_align_names_uses_each_name_once():
    assert align_names(["A. Lee", "A. Lee"], ["Ann Lee"]) == {0: 0}


@pytest.fixture
def processor(monkeypatch):
    monkeypatch.setenv("S2_API_KEY", "test")
    return PaperProcessor(request_delay=0)


def _authors(pp, keys):
    return [
        (pp.author_map[k]["name"], pp.author_map[k]["raw_name"]) for k in keys
    ]


def test_merge_authors_drops_pdf_names_that_name_no_author(processor):
    # "Parveen Azam Ali and Roger Watson", split into three names by the parse.
    keys = processor._merge_authors(
        ["Parveen Azam", "Ali", "Roger Watson"],
        [{"name": "P. Ali", "authorId": "1"}, {"name": "R. Watson", "authorId": "2"}],
        [],
    )

    assert _authors(processor, keys) == [("P. Ali", "Ali"), ("R. Watson", "Roger Watson")]
    assert len(processor.author_map) == 2


def test_merge_authors_lists_each_author_once(processor):
    keys = processor._merge_authors(
        ["Jaime A Teixeira Da", "Silva", "Silva"],
        [{"name": "J. A. Teixeira da Silva"}, {"name": "Serhii Nazarovets"}],
        [],
    )

    assert [processor.author_map[k]["name"] for k in keys] == [
        "J. A. Teixeira da Silva",
        "Serhii Nazarovets",
    ]


def test_merge_authors_fills_orcids_by_name(processor):
    keys = processor._merge_authors(
        [],
        [{"name": "A. Smith", "authorId": "1"}, {"name": "B. Jones", "authorId": "2"}],
        [
            {"name": "Bob Jones", "orcid": "https://orcid.org/0000-0000-0000-0002"},
            {"name": "Carl Extra", "orcid": "https://orcid.org/0000-0000-0000-0003"},
            {"name": "Ann Smith", "orcid": "https://orcid.org/0000-0000-0000-0001"},
        ],
    )

    assert [processor.author_map[k]["orcid"] for k in keys] == [
        "0000-0000-0000-0001",
        "0000-0000-0000-0002",
    ]


def test_merge_authors_without_api_authors_uses_the_pdf_names(processor):
    keys = processor._merge_authors(["Ann Lee", " ", "Bo Chen"], [], [])

    assert _authors(processor, keys) == [("Ann Lee", "Ann Lee"), ("Bo Chen", "Bo Chen")]


def test_enrichment_rejects_title_matches_of_other_works(processor, monkeypatch):
    ref = {"ref_id": 1, "title": "The peer-review process", "authors": ["Fytton Rowland"], "year": "2002"}
    other = {"paperId": "x", "title": "The Peer Review Process", "authors": [{"name": "L. D. Willis"}], "year": 2024}
    right = {
        "id": "W2",
        "title": "The peer-review process",
        "publication_year": 2002,
        "authorships": [{"author": {"display_name": "Fytton Rowland", "orcid": None}}],
    }
    wrong = {
        "id": "W1",
        "title": "The Peer Review Process",
        "publication_year": 2024,
        "authorships": [{"author": {"display_name": "L. D. Willis", "orcid": None}}],
    }
    monkeypatch.setattr(processor.s2, "lookup_by_identifiers", lambda refs: {})
    monkeypatch.setattr(processor.s2, "search_title", lambda title: "x")
    monkeypatch.setattr(processor.s2, "get_paper", lambda paper_id: other)
    monkeypatch.setattr(processor.openalex, "lookup_by_dois", lambda refs: {})
    monkeypatch.setattr(processor.openalex, "_get", lambda params: {"results": [wrong, right]})

    [paper] = processor.enrich_paper_data([ref])

    assert paper["external_ids"] == {"OpenAlex": "W2"}
    assert paper["year"] == 2002
    assert _authors(processor, paper["author"]) == [("Fytton Rowland", "Fytton Rowland")]


@pytest.mark.parametrize(
    "ref, printed",
    [
        ({"doi": "10.5195/JMLA.2018.280", "raw_reference": "Fricke. 2018. Semantic Scholar. doi:10.5195/jmla.2018.280"}, True),
        ({"doi": "10.1145/3544548.3581", "raw_reference": "A. B. 2023. T. doi:10.1145/3544548.\n3581"}, True),
        ({"doi": "10.1089/glre.2011.15610", "raw_reference": "Georgia Court of Appeals. 2025. Shahid v. Esaam."}, False),
        ({"arxiv_id": "2301.00001", "raw_reference": "A. B. 2023. T. arXiv preprint."}, False),
        ({"doi": "10.1/x"}, True),  # no raw text to check
        ({"raw_reference": "A. B. 2023. T."}, True),  # no ids
    ],
)
def test_ids_printed(ref, printed):
    assert ids_printed(ref) is printed


def test_enrichment_checks_a_doi_the_pdf_does_not_print(processor, monkeypatch):
    # GROBID's CrossRef lookup gave this court case another case's DOI.
    ref = {
        "ref_id": 1,
        "title": "Shahid v. Esaam",
        "authors": [],
        "year": "2025",
        "doi": "10.1089/glre.2011.15610",
        "raw_reference": "Georgia Court of Appeals. 2025. Shahid v. Esaam. No. A25A0196.",
    }
    damani = {"paperId": "d", "title": "State of Georgia v. Damani", "authors": [], "year": 2011,
              "externalIds": {"DOI": "10.1089/glre.2011.15610"}}
    monkeypatch.setattr(processor.s2, "lookup_by_identifiers", lambda refs: {1: damani})
    monkeypatch.setattr(processor.s2, "search_title", lambda title: None)
    monkeypatch.setattr(processor.openalex, "lookup_by_dois", lambda refs: {})
    monkeypatch.setattr(processor.openalex, "_get", lambda params: {"results": []})

    [paper] = processor.enrich_paper_data([ref])

    assert paper["could_not_find"]
    assert paper["title"] == "Shahid v. Esaam"
    assert paper["doi"] is None


def test_enrichment_keeps_a_doi_the_pdf_does_not_print_when_it_checks_out(processor, monkeypatch):
    ref = {
        "ref_id": 1,
        "title": "Does self-citation pay?",
        "authors": ["James H Fowler", "Dag W Aksnes"],
        "year": "2007",
        "doi": "10.1007/s11192-007-1777-2",
        "raw_reference": "James H Fowler and Dag W Aksnes. 2007. Does self-citation pay? Scientometrics 72, 3 (2007), 427-437.",
    }
    record = {"paperId": "f", "title": "Does self-citation pay?", "year": 2007, "references": [{"paperId": "r"}],
              "authors": [{"name": "J. Fowler", "externalIds": {"ORCID": "0000-0000-0000-0001"}},
                          {"name": "Dag W. Aksnes", "externalIds": {"ORCID": "0000-0000-0000-0002"}}],
              "externalIds": {"DOI": "10.1007/s11192-007-1777-2"}}
    monkeypatch.setattr(processor.s2, "lookup_by_identifiers", lambda refs: {1: record})
    monkeypatch.setattr(processor.openalex, "lookup_by_dois", lambda refs: {})

    [paper] = processor.enrich_paper_data([ref])

    assert paper["semantic_scholar_id"] == "f"
    assert paper["doi"] == "10.1007/s11192-007-1777-2"


def test_enrichment_without_a_matching_work_keeps_the_reference(processor, monkeypatch):
    ref = {"ref_id": 1, "title": "Thinking Fast and Slow", "authors": ["Daniel Kahneman"], "year": "2011"}
    review = {"paperId": "x", "title": "Thinking, Fast and Slow", "authors": [{"name": "S. O'Donohoe"}], "year": 2012}
    monkeypatch.setattr(processor.s2, "lookup_by_identifiers", lambda refs: {})
    monkeypatch.setattr(processor.s2, "search_title", lambda title: "x")
    monkeypatch.setattr(processor.s2, "get_paper", lambda paper_id: review)
    monkeypatch.setattr(processor.openalex, "lookup_by_dois", lambda refs: {})
    monkeypatch.setattr(processor.openalex, "_get", lambda params: {"results": []})

    [paper] = processor.enrich_paper_data([ref])

    assert paper["could_not_find"]
    assert paper["year"] == "2011"
    assert _authors(processor, paper["author"]) == [("Daniel Kahneman", "Daniel Kahneman")]


@pytest.mark.parametrize(
    "a, b, possible",
    [
        ("V. Lai", "Vivian Lai", True),
        ("Daniel Weld", "Daniel S. Weld", True),
        ("Joseph Chee Chang", "J. Chang", True),
        ("Nicholas J L Brown", "Nicholas J. L. Brown", True),
        ("Ling-Xi Gong", "Ling Xi Gong", True),
        ("Rohit Arora", "Rahul K. Arora", False),
        ("David B. Allison", "David R. Allison", False),
        ("Cha-Cha Chen", "Chaomei Chen", False),
        ("A. Brown", "A. Bannach-Brown", False),  # surname must be whole
        ("Massey", "Cade Massey", False),  # no first name to go on
    ],
)
def test_can_be_one_person(a, b, possible):
    assert can_be_one_person(a, b) is possible


def _paper(pp, *names_and_ids):
    """An author key list, resolving (name, s2 id) pairs like _merge_authors."""
    return [pp._resolve_author(name=name, s2_id=s2_id) for name, s2_id in names_and_ids]


def _names(pp, keys):
    return [pp.author_map[k]["name"] for k in keys]


def test_merge_duplicate_authors_merges_names_with_a_coauthor_in_common(processor):
    # S2 gave Vivian Lai two author ids and spelled her name two ways.
    p1 = _paper(processor, ("Vivian Lai", "1"), ("Chenhao Tan", "9"))
    p2 = _paper(processor, ("V. Lai", "2"), ("Chenhao Tan", "9"))

    assert processor._merge_duplicate_authors([p1, p2]) == 1

    assert p1 == p2
    assert _names(processor, p2) == ["Vivian Lai", "Chenhao Tan"]
    assert len(processor.author_map) == 2
    # Either S2 id now finds the merged author.
    assert processor._resolve_author(name="V. Lai", s2_id="2") == p1[0]


def test_merge_duplicate_authors_needs_more_than_a_name(processor):
    lists = [_paper(processor, ("Qian Yang", "1")), _paper(processor, ("Qian Yang", "2"))]

    assert processor._merge_duplicate_authors(lists) == 0


def test_merge_duplicate_authors_keeps_people_with_different_orcids_apart(processor):
    a = processor._resolve_author(name="Shi Feng", s2_id="1", orcid="0000-0000-0000-0001")
    b = processor._resolve_author(name="Shi Feng", s2_id="2", orcid="0000-0000-0000-0002")
    c = processor._resolve_author(name="Jordan Boyd-Graber", s2_id="9")

    assert processor._merge_duplicate_authors([[a, c], [b, c]]) == 0


def test_merge_duplicate_authors_keeps_coauthors_of_one_paper_apart(processor):
    # Rohit Arora and Rahul K. Arora ('R. Arora') wrote one paper together.
    together = _paper(processor, ("Rohit Arora", "1"), ("R. Arora", "2"), ("Paul Cento", "9"))
    other = _paper(processor, ("R. Arora", "3"), ("Paul Cento", "9"))

    assert processor._merge_duplicate_authors([together, other]) == 1

    # The other paper's 'R. Arora' joins the one spelled alike, not Rohit.
    assert other[0] == together[1]
    assert _names(processor, together) == ["Rohit Arora", "R. Arora", "Paul Cento"]


def test_merge_duplicate_authors_keeps_merged_names_compatible(processor):
    # 'C. Chen' could be either; it can't make Cha-Cha and Chaomei one person.
    lists = [
        _paper(processor, ("C. Chen", "1"), ("Ann Lee", "8"), ("Bo Wu", "9")),
        _paper(processor, ("Cha-Cha Chen", "2"), ("Ann Lee", "8"), ("Bo Wu", "9")),
        _paper(processor, ("Chaomei Chen", "3"), ("Ann Lee", "8")),
    ]

    assert processor._merge_duplicate_authors(lists) == 1

    assert lists[0][0] == lists[1][0] != lists[2][0]  # two shared co-authors beat one
    assert _names(processor, [lists[0][0], lists[2][0]]) == ["Cha-Cha Chen", "Chaomei Chen"]


def test_merge_duplicate_authors_repeats_until_nothing_merges(processor):
    # Head's two keys share Weld; once they're one, Lo's two keys share Head.
    lists = [
        _paper(processor, ("Andrew Head", "1"), ("Kyle Lo", "3")),
        _paper(processor, ("A. Head", "2"), ("K. Lo", "4")),
        _paper(processor, ("Andrew Head", "1"), ("Daniel S. Weld", "5")),
        _paper(processor, ("A. Head", "2"), ("Daniel S. Weld", "5")),
    ]

    assert processor._merge_duplicate_authors(lists) == 2

    assert lists[0] == lists[1]
    assert _names(processor, lists[1]) == ["Andrew Head", "Kyle Lo"]


def test_manuscript_author_spelled_differently_in_a_reference_is_one_author(processor):
    ref = {"title": "P1", "ref_id": 1, "author": _paper(processor, ("R. Maciejewski", "1"), ("Rolando Garcia", "2"))}

    _, entities = processor.assign_entity_keys(
        [ref], {"title": "M", "authors": ["Rolando Garcia", "Ross Maciejewski"], "year": "2026"}
    )

    assert set(entities["citations"]["citation-0"]["author"]) == set(ref["author"])
    assert sorted(a["standardized_name"] for a in entities["authors"]) == ["Rolando Garcia", "Ross Maciejewski"]
