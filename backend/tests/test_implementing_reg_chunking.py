"""Check implementing regulations, including annexes, tables and chunk limits."""

from collections import Counter

import pytest

from compliance_search.ingestion.local_output import PARSED_FOLDER
from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.verification.check_chunks import find_problems
from compliance_search.ingestion.chunking.chunker import chunk_elements
from compliance_search.ingestion.chunking.chunk_documents import read_elements
from compliance_search.ingestion.chunking.chunks import pack, render, split_text
from compliance_search.ingestion.chunking.metadata import infer_metadata
from compliance_search.ingestion.chunking.units.draft import Block
from compliance_search.ingestion.chunking.units.tables import markdown_header

METADATA = {"id": "32024R2956_EN", "family_id": "32024R2956", "version_date": "2024-11-29", "language": "EN",
            "doc_type": "implementing_regulation", "title": "Implementing Regulation (EU) 2024/2956"}
HEADER = ["Column Code", "Column Name", "Type", "Fill-in Instruction", "Fill-in Option"]


def element(text, label="text", page=1, marker=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    return result


def table(rows, page):
    return {"label": "table", "page": page, "pages": [page], "text": "", "rows": rows}


def document(recitals=(), articles=(), annexes=()):
    """A minimal English regulation: the section starts the chunker looks for, plus the given elements."""
    return [element("COMMISSION IMPLEMENTING REGULATION (EU) 2024/2956", "section_header"),
            element("THE EUROPEAN COMMISSION,"), element("Whereas:"), *recitals,
            element("HAS ADOPTED THIS REGULATION:"), *articles,
            element("This Regulation shall be binding in its entirety and directly applicable in all Member States."),
            element("Done at Brussels, 29 November 2024."), *annexes]


def annex(*content, page=7):
    return [element("ANNEX I", "section_header", page), element("Instructions", "section_header", page), *content]


def template(code, name, *tables):
    return annex(element(f"Instructions to complete template {code} - {name}", "text", 10), *tables)


def by_label(chunks):
    return {chunk.label: chunk for chunk in chunks}


def keys(chunks):
    return [normalize_article(chunk.family_id, chunk.label) for chunk in chunks]


# --- level 1 and recitals, articles ---------------------------------------------------

# Does a recital lose its "(N)" and get the label "Recital N"?
def test_recital():
    [chunk] = chunk_elements(document(recitals=[element("It is necessary.", "list_item", marker="(1)")]), METADATA)

    assert (chunk.label, chunk.text, chunk.chunk_id) == ("Recital 1", "It is necessary.", "32024R2956_EN#recital#001#part-001")


# Are the sections of a German act found: recital, article and an annex with an Arabic number?
def test_german_sections():
    elements = [element("DURCHFÜHRUNGSVERORDNUNG (EU) 2025/302 DER KOMMISSION", "section_header"),
                element("DIE EUROPÄISCHE KOMMISSION -"), element("in Erwägung nachstehender Gründe:"),
                element("(1) Um sicherzustellen, dass …"), element("HAT FOLGENDE VERORDNUNG ERLASSEN:"),
                element("Artikel 1", "section_header"), element("Vorlage", "section_header"), element("(1) Finanzunternehmen …"),
                element("Diese Verordnung ist in allen ihren Teilen verbindlich und gilt unmittelbar in jedem Mitgliedstaat."),
                element("ANHANG 2", "section_header", 6), element("Datenglossar", "text", 6)]

    chunks = chunk_elements(elements, METADATA)

    assert keys(chunks) == ["recital:1", "art:1", "annex:II"]


# Is the binding clause left out of the last article?
def test_final_formula_is_skipped():
    articles = [element("Article 7", "section_header"), element("Entry into force", "section_header"),
                element("This Regulation shall enter into force on the twentieth day.")]

    [chunk] = chunk_elements(document(articles=articles), METADATA)

    assert chunk.text == "This Regulation shall enter into force on the twentieth day."


# Does an article keep its paragraph numbers that Docling put into the marker?
def test_article_keeps_paragraph_numbers():
    articles = [element("Article 4", "section_header"), element("Data format requirement", "section_header"),
                element("Each template shall be completed.", "list_item", marker="1."),
                element("(a) accuracy;", "list_item", marker="")]

    [chunk] = chunk_elements(document(articles=articles), METADATA)

    assert (chunk.title, chunk.text) == ("Data format requirement", "1. Each template shall be completed.\n\n(a) accuracy;")


# Do CHAPTER and Section headings in the enacting terms go into the headings of the articles?
def test_chapter_and_section_headings():
    articles = [element("CHAPTER I", "section_header"), element("General provisions", "section_header"),
                element("Article 1", "section_header"), element("Scope", "section_header"), element("It applies."),
                element("Section 1", "section_header"), element("Templates", "section_header"),
                element("Article 2", "section_header"), element("Use", "section_header"), element("Use them.")]

    first, second = chunk_elements(document(articles=articles), METADATA)

    assert first.headings == ["CHAPTER I – General provisions"]
    assert second.headings == ["CHAPTER I – General provisions", "Section 1 – Templates"]


# Are footnotes skipped, also when Docling calls them list items?
def test_footnotes_are_skipped():
    recitals = [element("It is necessary.", "list_item", marker="(1)"),
                element("( 1 ) OJ L 333, 27.12.2022, p. 1.", "footnote"),
                element("( 2 ) Directive 2009/65/EC of the European Parliament.", "list_item", marker="")]

    [chunk] = chunk_elements(document(recitals=recitals), METADATA)

    assert chunk.text == "It is necessary."


# Is content on the pages after the signature Annex I, also without an "ANNEX I" heading (32024R3172)?
def test_annex_without_heading_is_annex_one():
    annexes = [element("Template EU OV1 – Overview", "section_header", 2), element("Fill in the overview.", "text", 2)]

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert keys(chunks) == ["tpl:EU-OV1"]
    assert chunks[0].headings == ["Annex I"]


# --- column definitions ------------------------------------------------------------------

# Does every row of a column-definition table become a chunk, whatever the letter of its code?
def test_column_with_any_prefix_becomes_chunk():
    rows = [HEADER, ["C_01.00.0010", "Own funds", "Monetary", "Report the own funds.", "Mandatory"]]

    chunks = chunk_elements(document(annexes=template("C_01.00", "Own funds", table(rows, 25))), METADATA)
    chunk = by_label(chunks)["Annex I – C_01.00.0010"]

    assert normalize_article(chunk.family_id, chunk.label) == "col:C_01.00.0010"
    assert chunk.chunk_id == "32024R2956_EN#annex#C_01.00.0010#part-001"
    assert chunk.headings[-1] == "Instructions to complete template C_01.00 - Own funds"
    assert chunk.text.endswith("Fill-in Instruction: Report the own funds.\nFill-in Option: Mandatory")


# Are the field names taken from the table header, so a German table keeps its own names?
def test_column_fields_come_from_header():
    rows = [["Spaltencode", "Bezeichnung", "Anleitung"], ["B_01.01.0010", "LEI", "Den LEI angeben."]]

    chunk = by_label(chunk_elements(document(annexes=template("B_01.01", "Unternehmen", table(rows, 10))), METADATA))["Annex I – B_01.01.0010"]

    assert chunk.text == "Spaltencode: B_01.01.0010\nBezeichnung: LEI\nAnleitung: Den LEI angeben."


# Is a row read right when Docling puts the column code last, or code and name into one cell?
def test_rotated_and_merged_cells():
    rows = [HEADER, ["Country of the branch", "Country", "Identify the ISO code.", "Mandatory", "B_01.03.0040"],
            ["B_01.03.0050 Currency", "Currency", "Identify the currency.", "Optional"]]

    chunks = by_label(chunk_elements(document(annexes=template("B_01.03", "List of branches", table(rows, 14))), METADATA))

    assert chunks["Annex I – B_01.03.0040"].text.startswith("Column Code: B_01.03.0040\nColumn Name: Country of the branch\nType: Country")
    assert chunks["Annex I – B_01.03.0050"].text.startswith("Column Code: B_01.03.0050\nColumn Name: Currency\nType: Currency")


# Is a row that runs on across a page break added to its column, with both pages?
def test_continuation_row_joins_previous_column():
    first = table([HEADER, ["B_01.01.0040", "Type of financial entity", "Closed set of options", "1. credit institutions;", "Mandatory"]], 10)
    second = table([HEADER, ["", "", "", "2. payment institutions;", ""]], 11)

    chunk = by_label(chunk_elements(document(annexes=template("B_01.01", "Entity", first, second)), METADATA))["Annex I – B_01.01.0040"]

    assert "1. credit institutions; 2. payment institutions;" in chunk.text
    assert (chunk.page_start, chunk.page_end) == (10, 11)


# Does instruction text that Docling shifts into the next table header and row go back to its column?
def test_shifted_instruction_goes_back():
    first = table([HEADER, ["B_07.01.0070", "Exit plan", "[Yes/No]", "One of the options shall be used: 1. Yes;", "Mandatory"]], 34)
    second = table([[*HEADER[:3], "Fill-in Instruction 2. No;", "Fill-in Option"],
                    ["B_07.01.0080", "Reintegration", "Closed set of options", "3. Maybe. One of the options shall be used: 1. Easy.", "Mandatory"]], 35)

    chunks = by_label(chunk_elements(document(annexes=template("B_07.01", "Assessment", first, second)), METADATA))

    assert "Fill-in Instruction: One of the options shall be used: 1. Yes; 2. No; 3. Maybe.\n" in chunks["Annex I – B_07.01.0070"].text
    assert "Fill-in Instruction: One of the options shall be used: 1. Easy.\n" in chunks["Annex I – B_07.01.0080"].text


# Does a table where the same column code repeats (an example or crosswalk table) stay a Markdown table?
def test_repeated_codes_stay_a_table():
    rows = [["Column Code", "Column Name", "Option"],
            ["B_02.01.0020", "Type of arrangement", "1. Standalone"], ["B_02.01.0020", "Type of arrangement", "2. Overarching"]]

    [chunk] = chunk_elements(document(annexes=template("B_99.01", "Terminology", table(rows, 35))), METADATA)

    assert normalize_article(chunk.family_id, chunk.label) == "annex:I"
    assert "| B_02.01.0020 | Type of arrangement | 2. Overarching |" in chunk.text


# Is a long annex table split between rows, with the table header in every part?
def test_annex_table_split_repeats_header():
    rows = [["", "Type of entity", "List of activities"]] + [[f"({letter})", "entity " * 20, "activity " * 40] for letter in "abcdefghijkl"]
    annexes = [element("ANNEX II", "caption", 37), element("List of activities by type of entity", "section_header", 37), table(rows, 37)]

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert len(chunks) > 1
    assert all(chunk.text.startswith("| Type of entity | List of activities |") for chunk in chunks)
    assert all(len(chunk.embedding_text) <= 4000 for chunk in chunks)
    assert [chunk.chunk_id for chunk in chunks][:2] == ["32024R2956_EN#annex#II#part-001", "32024R2956_EN#annex#II#part-002"]


@pytest.mark.parametrize("first_header, second_header, expected", [
    (None, None, "A\n\nB"),
    (None, "H", "A\n\nH\nB"),
    ("H", None, "H\nA\n\nB"),
    ("H", "H", "H\nA\nB"),
    ("H", "K", "H\nA\n\nK\nB"),
])
def test_pack_counts_separators_and_table_headers_at_the_limit(first_header, second_header, expected):
    blocks = [Block("A", {1}, first_header), Block("B", {2}, second_header)]

    assert [render(part) for part in pack(blocks, len(expected))] == [expected]
    first, second = pack(blocks, len(expected) - 1)
    assert render(first) == (f"{first_header}\nA" if first_header else "A")
    assert render(second) == (f"{second_header}\nB" if second_header else "B")


def test_pack_repeats_the_header_and_counts_it_again_after_a_split():
    rows = [Block(value, {1}, "Header") for value in "ABCDE"]
    parts = pack(rows, limit=len("Header\nA\nB"))

    assert [render(part) for part in parts] == ["Header\nA\nB", "Header\nC\nD", "Header\nE"]


@pytest.mark.parametrize("remaining", [0, -1])
def test_table_header_leaving_no_room_for_a_row_fails_the_document(remaining):
    rows = [["Identifier", "Service"], ["S01", "Project management"]]
    elements = document(annexes=annex(element("Introduction."), table(rows, 7)))
    [chunk] = chunk_elements(elements, METADATA)
    # The table starts a fresh chunk when it no longer fits after the introduction.
    context = chunk.embedding_text.split("\n", 1)[0]
    limit = len(f"{context}\n{markdown_header(rows[0])}\n") + remaining

    with pytest.raises(ValueError, match="Page 7: table header leaves no room"):
        chunk_elements(elements, METADATA, max_chars=limit)


def test_long_table_row_keeps_its_header_and_advances_by_half_a_piece():
    row = Block("x" * 999 + "!", {7}, "Header", {42})
    parts = pack([row], limit=len("Header\n") + 300)

    assert parts == [[Block(row.text[start:start + 300], {7}, "Header", {42})]
                     for start in (0, 150, 300, 450, 600, 750)]


def test_overlap_uses_the_actual_sentence_break_and_respects_the_configured_maximum():
    text = "a" * 299 + ". " + "b" * 500
    assert split_text(text, 500, 400) == [text[:300], text[150:650], text[400:]]
    assert split_text("x" * 1200, 1000, 400) == ["x" * 1000, "x" * 600]


# Is the repeated header of a table on the next page dropped?
def test_repeated_table_header_is_dropped():
    header = ["Identifier", "Type of ICT services"]
    annexes = [element("ANNEX III", "section_header", 40), table([header, ["S01", "Project management"]], 40),
               table([header, ["S17", "Cloud services"]], 41)]

    [chunk] = chunk_elements(document(annexes=annexes), METADATA)

    assert chunk.text.count("Identifier") == 1 and "| S17 | Cloud services |" in chunk.text


# --- Pillar 3 templates -------------------------------------------------------------------

# Do English and German template headings become tpl:EU-… units?
def test_eu_templates_in_english_and_german():
    annexes = annex(element("Template EU OV1 – Overview of risk weighted exposure amounts", "section_header"), element("Fill in OV1."),
                    element("Table EU OVA - Institution risk management approach", "section_header"), element("Describe OVA."),
                    element("Meldebogen EU KM1 – Schlüsselparameter", "section_header"), element("KM1 ausfüllen."),
                    element("Tabelle EU-OVB – Angaben zur Unternehmensführung", "section_header"), element("OVB beschreiben."))

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert keys(chunks) == ["tpl:EU-OV1", "tpl:EU-OVA", "tpl:EU-KM1", "tpl:EU-OVB"]
    assert chunks[0].title == "Overview of risk weighted exposure amounts"
    assert chunks[0].headings == ["ANNEX I – Instructions"]


# Does a template heading without text after it stay text of the annex instead of an empty chunk?
def test_template_without_text_makes_no_empty_chunk():
    annexes = annex(element("Template EU KM1 – Key metrics", "section_header"),
                    element("Template EU OV1 – Overview", "section_header"), element("Fill in OV1."))

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert keys(chunks) == ["annex:I", "tpl:EU-OV1"]
    assert chunks[0].text == "Template EU KM1 – Key metrics"


# Is a list of contents (sections and templates in a row) kept as text, without setting the section of what follows?
def test_contents_list_sets_no_context():
    annexes = annex(element("Section 1 - 'Overview'", "text"), element("Template EU OV1 - Overview", "text"),
                    element("Section 2 - 'Metrics'", "section_header"), element("Template EU KM1 - Key metrics", "list_item", marker=""),
                    element("Template EU OV1 - Overview", "section_header", 8), table([["a", "b"], ["1", "2"]], 8))

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert keys(chunks) == ["annex:I", "tpl:EU-OV1"]
    assert chunks[1].headings == ["ANNEX I – Instructions"]
    assert chunks[0].text.endswith("Template EU KM1 - Key metrics")


# Does a caption that Docling puts after the table it stands above go back in front of it (32024R3172)?
def test_caption_after_its_table_goes_first():
    first = {**table([["a", "b"], ["1", "2"]], 18), "bbox": {"t": 718, "b": 541, "coord_origin": "BOTTOMLEFT"}}
    caption = {**element("Template EU CMS1 - Comparison", "caption", 18), "bbox": {"t": 747, "b": 737, "coord_origin": "BOTTOMLEFT"}}
    annexes = annex(element("Template EU OV1 - Overview", "section_header", 17), element("Fill in OV1.", page=17), first, caption, page=17)

    chunks = by_label(chunk_elements(document(annexes=annexes), METADATA))

    assert chunks["Template EU OV1"].text == "Fill in OV1."
    assert chunks["Template EU CMS1"].text.startswith("| a | b |")


# Does "EU CVA 1" with a space give the same template key as "EU CVA1"?
def test_template_code_with_space():
    annexes = annex(element("Template EU CVA 1 - Credit valuation adjustment", "section_header"), element("Fill in CVA1."))

    [chunk] = chunk_elements(document(annexes=annexes), METADATA)

    assert (chunk.label, normalize_article(chunk.family_id, chunk.label)) == ("Template EU CVA1", "tpl:EU-CVA1")


# Does a template that appears twice get two different chunk_ids?
def test_repeated_template_gets_unique_chunk_id():
    annexes = annex(element("Template EU OV1", "section_header"), element("First."),
                    element("PART 2", "section_header"), element("Template EU OV1", "section_header"), element("Second."))

    chunks = chunk_elements(document(annexes=annexes), METADATA)

    assert keys(chunks) == ["tpl:EU-OV1", "tpl:EU-OV1"]
    assert len({chunk.chunk_id for chunk in chunks}) == 2


# --- metadata --------------------------------------------------------------------------------

# Are number, date and language read from a German header?
def test_infer_metadata_german():
    elements = [element("DURCHFÜHRUNGSVERORDNUNG (EU) 2025/302 DER KOMMISSION", "section_header"),
                element("vom 23. Oktober 2024", "section_header")]

    metadata = infer_metadata("32025R0302_DE", elements)

    assert (metadata["title"], metadata["version_date"], metadata["family_id"], metadata["language"]) == (
        "Durchführungsverordnung (EU) 2025/302", "2024-10-23", "32025R0302", "DE")


# --- real documents (Docling output in out/) ---------------------------------------------------

DEFAULT_INPUT = PARSED_FOLDER / "docling" / "implementing_regulation" / "32024R2956_EN" / "elements.jsonl"
GERMAN_INPUT = PARSED_FOLDER / "docling" / "implementing_regulation" / "32025R0302_DE" / "elements.jsonl"
PILLAR3_INPUT = PARSED_FOLDER / "docling" / "implementing_regulation" / "32024R3172_EN" / "elements.jsonl"


def real_chunks(path):
    elements = read_elements(path)
    return chunk_elements(elements, infer_metadata(path.parent.name, elements))


def unit_keys(chunks):
    return Counter(normalize_article(chunk.family_id, chunk.label).split(":")[0] for chunk in chunks if chunk.chunk_part == 1)


# Does 32024R2956_EN give 15 recitals, 7 articles, 98 columns and Annex I–IV, with no problems?
@pytest.mark.skipif(not DEFAULT_INPUT.exists(), reason="Docling output of 32024R2956_EN not in out/")
def test_real_english_document():
    chunks = real_chunks(DEFAULT_INPUT)
    annexes = {chunk.label for chunk in chunks if chunk.label.startswith("Annex") and " – " not in chunk.label}

    assert (unit_keys(chunks)["recital"], unit_keys(chunks)["art"], unit_keys(chunks)["col"]) == (15, 7, 98)
    assert annexes == {"Annex I", "Annex II", "Annex III", "Annex IV"}
    assert find_problems(chunks) == []
    assert not any("ELI: http" in chunk.text for chunk in chunks)


# Does 32025R0302_DE give 12 recitals, Artikel 1–9 and Anhang I–IV, with no problems?
@pytest.mark.skipif(not GERMAN_INPUT.exists(), reason="Docling output of 32025R0302_DE not in out/")
def test_real_german_document():
    chunks = real_chunks(GERMAN_INPUT)

    assert (unit_keys(chunks)["recital"], unit_keys(chunks)["art"]) == (12, 9)
    assert {key for key in keys(chunks) if key.startswith("annex:")} == {"annex:I", "annex:II", "annex:III", "annex:IV"}
    assert find_problems(chunks) == []


# Does 32024R3172_EN (Annex I without heading, Pillar 3 templates) give tpl:EU-… units and Annex I–II, with no problems?
@pytest.mark.skipif(not PILLAR3_INPUT.exists(), reason="Docling output of 32024R3172_EN not in out/")
def test_real_pillar3_document():
    chunks = real_chunks(PILLAR3_INPUT)
    templates = {key for key in keys(chunks) if key.startswith("tpl:")}

    assert {"tpl:EU-OV1", "tpl:EU-KM1", "tpl:EU-CVA1", "tpl:EU-CAE1"} <= templates
    assert {key for key in keys(chunks) if key.startswith("annex:")} == {"annex:I", "annex:II"}
    assert find_problems(chunks) == []


def test_adjacent_recitals_keep_separate_text_and_pages():
    source = document(recitals=[
        element("First reason.", "list_item", 1, "(1)"),
        element("Second reason.", "list_item", 2, "(2)"),
    ])

    chunks = chunk_elements(source, METADATA)

    assert [(c.label, c.text, c.page_start, c.page_end) for c in chunks] == [
        ("Recital 1", "First reason.", 1, 1),
        ("Recital 2", "Second reason.", 2, 2),
    ]
