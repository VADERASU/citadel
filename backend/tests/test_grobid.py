from CITation.data.grobid import (
    extract_target_to_label_map,
    parse_citation_mentions,
    parse_tei_references,
)


def test_parse_citation_mentions_prefers_visible_label_over_target_id():
    tei_xml = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <text>
        <body>
          <p coords="3,10,10,500,20">
            Existing automated tools only partially address these problems.
            StatReviewer <ref type="bibr" target="#b6" coords="3,100,10,20,10">[32]</ref>
            and statcheck <ref type="bibr" target="#b7" coords="3,150,10,20,10">[22]</ref>
            target statistical reporting errors.
          </p>
        </body>
      </text>
    </TEI>
    """

    mentions = parse_citation_mentions(tei_xml)

    assert 32 in mentions
    assert 22 in mentions
    assert 7 not in mentions
    assert 8 not in mentions
    assert mentions[22][0]["page"] == 3
    assert "statcheck" in mentions[22][0]["text"]


def test_parse_citation_mentions_handles_multi_ref_group_with_punctuation():
    """``[22,30,32]`` is emitted by GROBID as three sibling ``<ref>`` tags
    whose visible labels are ``"[22,"``, ``"30,"``, and ``"32]"``. The
    fullmatch-only label parser used to return ``None`` for the first two
    (trailing comma) and fall back to the target attribute, which can be
    off-by-one. The leading-digit regex now binds each marker to the
    visible number even when surrounded by list punctuation.
    """
    tei_xml = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <text>
        <body>
          <p coords="2,10,10,500,20">
            Overlap detectors and statistical auditors
            <ref type="bibr" target="#b20" coords="2,100,10,15,10">[22,</ref>
            <ref type="bibr" target="#b28" coords="2,120,10,15,10">30,</ref>
            <ref type="bibr" target="#b30" coords="2,140,10,15,10">32]</ref>
            catch surface errors.
          </p>
        </body>
      </text>
    </TEI>
    """

    mentions = parse_citation_mentions(tei_xml)

    assert 22 in mentions
    assert 30 in mentions
    assert 32 in mentions
    # Off-by-one target ids (#b20/#b28) should NOT have been used.
    assert 21 not in mentions
    assert 29 not in mentions
    for ref_num, expected_label in [(22, "[22,"), (30, "30,"), (32, "32]")]:
        occ = mentions[ref_num][0]["occurrences"][0]
        assert occ["ref_label"] == expected_label
        assert occ["page"] == 2


def test_parse_tei_references_uses_numeric_label_for_ref_id():
    tei_xml = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <listBibl>
        <biblStruct>
          <label>[22]</label>
          <analytic>
            <title level="a">statcheck</title>
            <author>
              <persName>
                <forename>Michèle</forename>
                <surname>Nuijten</surname>
              </persName>
            </author>
          </analytic>
          <monogr>
            <title level="j">None</title>
          </monogr>
          <imprint>
            <date when="2014" />
          </imprint>
        </biblStruct>
      </listBibl>
    </TEI>
    """

    parsed_refs, _ = parse_tei_references(tei_xml)

    assert len(parsed_refs) == 1
    assert parsed_refs[0]["ref_id"] == 22
    assert parsed_refs[0]["title"] == "statcheck"


def test_parse_tei_references_recovers_ref_id_from_raw_reference_when_label_missing():
    """GROBID can drop a non-publication entry (e.g. a software ref like
    "[1] 2008-2026. GROBID. https://github.com/kermitt2/grobid...") from
    the biblStruct list and emit the remaining entries without <label>
    elements. Falling back to enumerate index would then misalign ref_ids
    with the source PDF's numbering. The leading "[N]" of the raw
    reference text should be used to recover the original number.
    """
    tei_xml = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <listBibl>
        <biblStruct>
          <analytic>
            <title level="a">Peer review and the publication process</title>
          </analytic>
          <monogr>
            <title level="j">Nursing open</title>
            <imprint><date when="2016" /></imprint>
          </monogr>
          <note type="raw_reference">[2] Parveen Azam Ali and Roger Watson. 2016. Peer review and the publication process. Nursing open 3, 4 (2016), 193-202.</note>
        </biblStruct>
        <biblStruct>
          <analytic>
            <title level="a">statcheck: Extract statistics from articles and recompute p values</title>
          </analytic>
          <note type="raw_reference">[8] S. Epskamp and M.B. Nuijten. 2014. statcheck: Extract statistics from articles and recompute p values (R package version 1.0.0.).</note>
        </biblStruct>
      </listBibl>
    </TEI>
    """

    parsed_refs, _ = parse_tei_references(tei_xml)

    assert len(parsed_refs) == 2
    assert parsed_refs[0]["ref_id"] == 2
    assert parsed_refs[0]["title"] == "Peer review and the publication process"
    assert parsed_refs[1]["ref_id"] == 8
    assert "statcheck" in parsed_refs[1]["title"]


def test_parse_tei_references_recovers_ref_id_from_fulltext_label_map():
    """When GROBID's production build emits biblStructs without a <label>
    AND strips the leading "[N]" from raw_reference, neither in-place hint
    survives. The fulltext endpoint, however, preserves the original PDF
    label in each ``<ref type="bibr" target="#bN">[K]</ref>`` marker. The
    parser accepts an ``xml:id → PDF label`` map (built via
    :func:`extract_target_to_label_map` over the fulltext response) and
    must prefer it over the enumerate-index fallback.
    """
    references_tei = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <listBibl>
        <biblStruct xml:id="b0">
          <analytic>
            <title level="a">Peer review and the publication process</title>
          </analytic>
          <monogr>
            <title level="j">Nursing open</title>
            <imprint><date when="2016" /></imprint>
          </monogr>
          <note type="raw_reference">Parveen Azam Ali and Roger Watson. 2016. Peer review and the publication process. Nursing open 3, 4 (2016), 193-202.</note>
        </biblStruct>
        <biblStruct xml:id="b1">
          <analytic>
            <title level="a">Post retraction citations in context</title>
          </analytic>
          <note type="raw_reference">Judit Bar-Ilan and Gali Halevi. 2017. Post retraction citations in context.</note>
        </biblStruct>
      </listBibl>
    </TEI>
    """

    fulltext_tei = """
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <text>
        <body>
          <p coords="2,10,10,500,20">
            ... external scaffolding rather than better reviewer intentions alone
            <ref type="bibr" target="#b0">[2]</ref>.
          </p>
          <p coords="2,10,30,500,20">
            ... unacknowledged reliance on retracted sources
            <ref type="bibr" target="#b1">[3]</ref>.
          </p>
        </body>
      </text>
    </TEI>
    """

    label_map = extract_target_to_label_map(fulltext_tei)
    assert label_map == {"b0": 2, "b1": 3}

    parsed_refs, _ = parse_tei_references(references_tei, label_map=label_map)

    assert len(parsed_refs) == 2
    assert parsed_refs[0]["ref_id"] == 2
    assert parsed_refs[0]["title"] == "Peer review and the publication process"
    assert parsed_refs[1]["ref_id"] == 3
    assert parsed_refs[1]["title"] == "Post retraction citations in context"


def _fulltext(body, figure_caption=""):
    """A fulltext TEI whose figure's image is on page 2, from y=84 to y=295."""
    return f"""
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <text>
        <body>{body}</body>
        <back>
          <figure><figDesc>{figure_caption}</figDesc>
            <graphic coords="2,55.69,84.68,374.62,210.91" type="bitmap"/>
          </figure>
        </back>
      </text>
    </TEI>
    """


# The manuscript's own Fig. 1: GROBID left the figure without a caption, ended
# the paragraph with it, and put the rest of the sentence in a new paragraph.
MISPLACED_CAPTION = (
    '<p>Problems slip through: statistical inconsistencies <ref type="bibr" '
    'coords="1,111.53,524.57,14.99,8.84" target="#b19">[21]</ref> and reliance '
    'on retracted Fig. <ref type="figure" coords="2,61.35,311.15,3.07,4.10">1'
    "</ref>. Citadel is a peer review interface. Together, these views help "
    "reviewers.</p>"
    '<p>sources <ref type="bibr" coords="2,78.88,385.09,10.46,8.84" '
    'target="#b1">[3]</ref>. Each check is straightforward.</p>'
)


def test_caption_read_as_body_text_is_removed_and_the_sentence_rejoined():
    mentions = parse_citation_mentions(_fulltext(MISPLACED_CAPTION))

    text = (
        "Problems slip through: statistical inconsistencies [21] and reliance "
        "on retracted sources [3]. Each check is straightforward."
    )
    assert [m["text"] for m in mentions[21]] == [text]
    assert [m["text"] for m in mentions[3]] == [text]
    occurrence = mentions[3][0]["occurrences"][0]
    assert text[occurrence["char_offset"] :].startswith("[3]")


def test_caption_text_stays_when_the_figure_has_its_own_caption():
    tei = _fulltext(MISPLACED_CAPTION, figure_caption="Fig. 1. Citadel.")

    assert "Fig. 1. Citadel is" in parse_citation_mentions(tei)[21][0]["text"]


def test_in_text_figure_references_away_from_the_image_stay():
    """An in-text "Figure 1." looks like a caption label, but sits in the body
    text, far from the image."""
    body = (
        '<p>The interface is shown in Figure <ref type="figure" '
        'coords="2,61.35,370.00,3.07,4.10">1</ref>. It cites <ref type="bibr" '
        'target="#b1">[2]</ref>.</p>'
    )

    assert parse_citation_mentions(_fulltext(body))[2][0]["text"] == (
        "The interface is shown in Figure 1. It cites [2]."
    )


def test_only_paragraphs_split_mid_sentence_are_joined():
    body = (
        '<p>Two parts: (1) the first <ref type="bibr" target="#b0">[1]</ref>;</p>'
        "<p>(2) the second.</p>"
        '<p>Items end with a semicolon <ref type="bibr" target="#b3">[4]</ref>;</p>'
        "<p>and the next starts in lowercase.</p>"
        '<p>A sentence that ends <ref type="bibr" target="#b1">[2]</ref>.</p>'
        "<p>t-tests start this paragraph.</p>"
        '<p>A sentence cut by a page <ref type="bibr" target="#b2">[3]</ref> break'
        "</p><p>continues here.</p>"
    )
    mentions = parse_citation_mentions(_fulltext(body))

    assert mentions[1][0]["text"] == "Two parts: (1) the first [1];"
    assert mentions[4][0]["text"] == "Items end with a semicolon [4];"
    assert mentions[2][0]["text"] == "A sentence that ends [2]."
    assert (
        mentions[3][0]["text"] == "A sentence cut by a page [3] break continues here."
    )
