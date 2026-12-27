"""Check guideline section selection, paragraph boundaries and citation metadata."""

import pytest
from compliance_search.ingestion.chunking.chunker import chunk_elements, trace_elements
from compliance_search.ingestion.chunking.chunk_documents import read_elements
from compliance_search.ingestion.chunking.metadata import infer_doc_type, infer_metadata
from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.local_output import PARSED_FOLDER
from compliance_search.ingestion.verification.check_chunks import find_problems
from compliance_search.ingestion.verification.verify_viewer import category


def element(text, label="text", page=1, marker=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    return result


def heading(text, page=1):
    return element(text, "section_header", page)


def para(number, text, page=1):
    return element(text, "list_item", page, marker=f"{number}.")


def point(marker, text, page=1):
    return element(text, "list_item", page, marker=marker)


def table(rows, page=1):
    return {**element("", "table", page), "rows": rows}


def metadata(language="EN"):
    return {"id": f"EBA-GL-2099-01_{language}", "family_id": "EBA-GL-2099-01", "version_date": "2099-01-01",
            "language": language, "doc_type": "guideline", "title": "EBA Guidelines on testing (EBA/GL/2099/01)"}


def guideline_en(definitions=(), guidelines=()):
    """An English Final Report: summary and background before the guidelines, accompanying documents after."""
    return [element("EBA/GL/2099/01"), element("1 January 2099"), heading("Final Report on"),
            heading("EBA Guidelines on testing"),
            heading("Contents", 2), {**element("", "document_index", 2), "rows": [["Background", "Background", "6"]]},
            heading("Executive summary", 3), element("This report sums up the guidelines.", page=3),
            heading("Background", 4), para(1, "Background paragraph one.", 4), para(2, "Background paragraph two.", 4),
            heading("1. Compliance and reporting obligations", 5), heading("Status of these guidelines", 5),
            para(1, "This document contains guidelines.", 5), heading("Reporting requirements", 5),
            para(2, "Competent authorities must notify the EBA.", 5),
            heading("2. Subject matter, scope and definitions", 6), heading("Definitions", 6),
            para(3, "In addition, the following definitions apply:", 6), *definitions,
            heading("3. Implementation", 7), heading("Date of application", 7),
            para(4, "These guidelines apply from 31 December 2099.", 7),
            heading("4. Guidelines on testing", 8), *guidelines,
            heading("5. Accompanying documents", 9), heading("5.1 Draft cost-benefit analysis", 9),
            para(1, "Accompanying paragraph one.", 9)]


def paragraphs(chunks):
    return {chunk.label: chunk for chunk in chunks}


# Are only the paragraphs of the four numbered sections chunked, not those of the background or the annex?
def test_only_the_four_guideline_sections_are_chunked():
    chunks = chunk_elements(guideline_en(), metadata())

    assert [chunk.label for chunk in chunks] == ["Paragraph 1", "Paragraph 2", "Paragraph 3", "Paragraph 4"]
    assert chunks[0].chunk_id == "EBA-GL-2099-01_EN#paragraph#001#part-001"
    assert {chunk.unit_type for chunk in chunks} == {"paragraph"}
    assert chunks[0].text == "This document contains guidelines."
    assert normalize_article("EBA-GL-2099-01", chunks[-1].label) == "para:4"


# Does every element get the section of its heading, and are the table of contents and summary skipped?
def test_guideline_sections():
    trace = trace_elements(guideline_en(), metadata())

    sections = {row.text: row.section for row in trace.elements if row.text}
    assert sections["Background paragraph one."] == "background"
    assert sections["This report sums up the guidelines."] == "executive_summary"
    assert sections["Accompanying paragraph one."] == "accompanying_documents"
    assert trace.elements[5].drop_reason == "document index"


def test_only_the_actual_guideline_title_starts_the_section():
    elements = [heading("Contents"), element("4. Guidelines on testing ... 8"),
                element("4. Guidelines on testing", "list_item"), element("4. Guidelines on testing", "title")]

    trace = trace_elements(elements, metadata())

    assert [row.section for row in trace.elements] == ["contents", "contents", "contents", "guidelines"]


# Do the headings go from the section over Title and numbered section to the sub-section (DE)?
def test_heading_hierarchy():
    guidelines = [heading("Titel I - Verhältnismäßigkeit", 8), heading("1 Verhältnismäßigkeit", 8),
                  para(5, "Die Institute sollten …", 8), heading("Titel II - Prozess", 8),
                  heading("12 Analyse vor der Auslagerung", 8), heading("12.1 Aufsichtliche Bedingungen", 8),
                  para(6, "Die Institute sollten sicherstellen …", 8),
                  heading("13 Vertragsphase", 8), para(7, "Die Rechte und Pflichten …", 8)]
    elements = [heading("1. Einhaltung und Meldepflichten"), heading("Status dieser Leitlinien"),
                para(1, "Das vorliegende Dokument enthält Leitlinien."), heading("4. Leitlinien zu Auslagerungen", 8),
                *guidelines]

    chunks = paragraphs(chunk_elements(elements, metadata("DE")))

    assert chunks["Paragraph 1"].headings == ["1. Einhaltung und Meldepflichten", "Status dieser Leitlinien"]
    assert chunks["Paragraph 5"].headings == ["4. Leitlinien zu Auslagerungen", "Titel I - Verhältnismäßigkeit",
                                              "1 Verhältnismäßigkeit"]
    assert chunks["Paragraph 6"].headings == ["4. Leitlinien zu Auslagerungen", "Titel II - Prozess",
                                              "12 Analyse vor der Auslagerung", "12.1 Aufsichtliche Bedingungen"]
    assert chunks["Paragraph 7"].headings == ["4. Leitlinien zu Auslagerungen", "Titel II - Prozess", "13 Vertragsphase"]


# Do points, lines after a page break and "N." at the start of a text stay in their paragraph?
def test_paragraph_body():
    guidelines = [para(5, "Institutions should consider:", 8), point("a.", "the risks;", 8), point("i.", "legal;", 8),
                  point("", "and operational risks;", 9), element("6. Institutions should also document it.", page=9),
                  element("31 December 2099 is the deadline mentioned above.", page=9)]

    chunks = paragraphs(chunk_elements(guideline_en(guidelines=guidelines), metadata()))

    assert chunks["Paragraph 5"].text == ("Institutions should consider:\n\na. the risks;\n\ni. legal;\n\n"
                                          "and operational risks;")
    assert (chunks["Paragraph 5"].page_start, chunks["Paragraph 5"].page_end) == (8, 9)
    assert chunks["Paragraph 6"].text.startswith("Institutions should also document it.")


# Is a "3." whose number is not higher than the paragraph before a list inside it, not a new paragraph?
def test_lower_number_continues_paragraph():
    guidelines = [para(5, "The steps are:", 8), para(1, "plan;", 8), para(2, "act.", 8)]

    trace = trace_elements(guideline_en(guidelines=guidelines), metadata())

    assert [chunk.label for chunk in trace.chunks][-1] == "Paragraph 5"
    assert trace.chunks[-1].text == "The steps are:\n\n1. plan;\n\n2. act."
    assert next(row for row in trace.elements if row.text == "plan;").decisions == ["paragraph_number_not_increasing"]


# Is a defined term that Docling took for a heading ("Function" + "means …") kept in the paragraph?
def test_stray_header_joined_with_definition():
    definitions = [element("Outsourcing means an arrangement.", page=6), heading("Function", 6),
                   element("means any processes, services or activities.", page=6)]

    chunks = paragraphs(chunk_elements(guideline_en(definitions), metadata()))

    assert chunks["Paragraph 3"].text.endswith("Outsourcing means an arrangement.\n\n"
                                               "Function means any processes, services or activities.")
    assert chunks["Paragraph 4"].headings == ["3. Implementation", "Date of application"]


# Is a definitions table without header read row by row, its first row kept and a row over the page break joined?
def test_headerless_definition_table_over_page_break():
    definitions = [table([["Auslagerung", "Bezeichnet eine Vereinbarung."],
                          ["Kritische Funktion 10", "Bezeichnet jede Funktion, die"]], 6),
                   element("10 Die Formulierung beruht auf MiFID II.", "footnote", 6),
                   table([["", "als kritisch gilt."], ["Leitungsorgan", "Bezeichnet das Organ."]], 7)]

    trace = trace_elements(guideline_en(definitions), metadata("DE"))

    paragraph = paragraphs(trace.chunks)["Paragraph 3"]
    assert paragraph.text == ("In addition, the following definitions apply:\n\nAuslagerung: Bezeichnet eine Vereinbarung."
                              "\n\nKritische Funktion: Bezeichnet jede Funktion, die als kritisch gilt."
                              "\n\nLeitungsorgan: Bezeichnet das Organ.")
    assert (paragraph.page_start, paragraph.page_end) == (6, 7)
    second_table = [row for row in trace.elements if row.label == "table"][1]
    assert "table_row_over_page_break" in second_table.decisions


# Does an English definition that goes on the term read "Term means …"?
def test_english_definition_row():
    definitions = [table([["Service provider 28", "means a third-party entity."], ["Public cloud", "means open use."]], 6)]

    chunks = paragraphs(chunk_elements(guideline_en(definitions), metadata()))

    assert chunks["Paragraph 3"].text.endswith("Service provider means a third-party entity.\n\nPublic cloud means open use.")


# Is a table with a real header row still a Markdown table?
def test_table_with_header_stays_markdown():
    guidelines = [para(5, "The register contains:", 8), table([["Field", "Content"], ["Name", "The provider"]], 8)]

    chunks = paragraphs(chunk_elements(guideline_en(guidelines=guidelines), metadata()))

    assert chunks["Paragraph 5"].text.endswith("| Field | Content |\n|---|---|\n| Name | The provider |")


# Is a footnote URL that Docling left as a text line dropped (with its number), not added to the paragraph?
def test_leaked_url_footnote_dropped():
    guidelines = [para(5, "Institutions should assess ICT risks.", 8), element("36", page=8),
                  element("https://www.eba.europa.eu/documents/ict-risk.pdf", page=8)]

    trace = trace_elements(guideline_en(guidelines=guidelines), metadata())

    assert trace.chunks[-1].text == "Institutions should assess ICT risks."
    url = next(row for row in trace.elements if row.text.startswith("https://"))
    assert url.drop_reason == "footnote (a bare URL)"
    assert url.decisions == ["footnote_url_dropped"]


# Does any "5. …" heading after the guidelines end them, also with another wording?
def test_unknown_fifth_section_ends_guidelines():
    elements = [heading("4. Guidelines on testing"), heading("1 Scope"), para(1, "Guideline text."),
                heading("5. Annexes"), para(2, "Annex text.")]

    trace = trace_elements(elements, metadata())

    assert [chunk.label for chunk in trace.chunks] == ["Paragraph 1"]
    assert trace.elements[3].decisions == ["guideline_end_by_number"]


# Are doc type, family, date, language and title read from page 1 and the id?
@pytest.mark.parametrize("document_id, lines, title, language", [
    ("EBA-GL-2019-02_EN", ["EBA/GL/2019/02", "25 February 2019"], "EBA Guidelines on outsourcing arrangements", "EN"),
    ("EBA-GL-2019-02_DE", ["EBA/GL/2019/02", "25. Februar 2019"], "Leitlinien zu Auslagerungen", "DE"),
])
def test_guideline_metadata(document_id, lines, title, language):
    elements = [element(line) for line in lines] + [heading(title)]

    inferred = infer_metadata(document_id, elements)

    assert inferred == {"id": document_id, "family_id": "EBA-GL-2019-02", "version_date": "2019-02-25",
                        "language": language, "doc_type": "guideline", "title": f"{title} (EBA/GL/2019/02)"}


# Is a guideline known by the reference on page 1, also without an EBA id?
def test_guideline_doc_type_from_reference():
    assert infer_doc_type([element("EBA/GL/2019/02"), heading("Guidelines on outsourcing")], "outsourcing") == "guideline"


# --- the verify viewer ------------------------------------------------------------------

# Do paragraph chunks get their own filter group in the viewer?
def test_viewer_category_for_paragraphs():
    chunk = chunk_elements(guideline_en(), metadata())[0]

    assert category(chunk, "para:1") == "paragraph"


# --- real documents (skipped if the Docling output is not in out/) ---------------------

@pytest.mark.parametrize("document_id", ["EBA-GL-2019-02_DE", "EBA-GL-2019-02_EN"])
def test_real_guideline(document_id):
    path = PARSED_FOLDER / "docling" / "guideline" / document_id / "elements.jsonl"
    if not path.exists():
        pytest.skip(f"Docling output of {document_id} not in out/")
    elements = read_elements(path)

    chunks = chunk_elements(elements, infer_metadata(document_id, elements))

    labels = [chunk.label for chunk in chunks if chunk.chunk_part == 1]
    assert labels == [f"Paragraph {number}" for number in range(1, 120)]
    assert find_problems(chunks) == []
    definitions = paragraphs(chunks)["Paragraph 12"].text
    assert ("Function means any processes" in definitions or "Funktion: Bezeichnet jegliche Prozesse" in definitions)
    assert not any("https://" in chunk.text for chunk in chunks if chunk.label == "Paragraph 99")
    assert paragraphs(chunks)["Paragraph 18"].headings[0].startswith("4. ")


def test_adjacent_short_paragraphs_keep_separate_text_and_pages():
    source = guideline_en(guidelines=[para(5, "Yes.", 8), para(6, "No.", 9)])

    chunks = chunk_elements(source, metadata())

    assert [(c.label, c.text, c.page_start, c.page_end) for c in chunks[4:]] == [
        ("Paragraph 5", "Yes.", 8, 8),
        ("Paragraph 6", "No.", 9, 9),
    ]
