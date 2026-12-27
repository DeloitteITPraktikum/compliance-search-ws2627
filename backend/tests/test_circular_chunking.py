"""BaFin circulars: watermark removal, sections, MaRisk modules, BAIT/VAIT chapters and metadata."""
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, TextStringObject

from compliance_search.ingestion.chunking.chunker import chunk_elements, trace_elements
from compliance_search.ingestion.chunking.chunk_documents import read_elements
from compliance_search.ingestion.chunking.metadata import infer_doc_type, infer_metadata
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.units.circulars import layout_row
from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.local_output import PARSED_FOLDER, REPOSITORY_ROOT
from compliance_search.ingestion.parsing.watermarks import find_watermarked_pages
from compliance_search.ingestion.verification.check_chunks import find_problems
from compliance_search.ingestion.verification.verify_viewer import category


def element(text, label="text", page=1, marker=None, top=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    if top is not None:
        result["bbox"] = {"l": 50.0, "t": top, "r": 500.0, "b": top - 10, "coord_origin": "BOTTOMLEFT"}
    return result


def heading(text, page=1, top=None):
    return element(text, "section_header", page, top=top)


def table(rows, page=1):
    return {**element("", "table", page), "rows": rows}


def metadata(family, language="DE"):
    return {"id": f"RS-99-2099-BA_{language}", "family_id": family, "version_date": "2099-01-01",
            "language": language, "doc_type": "circular", "title": f"{family} – Rundschreiben 99/2099 (BA)"}


def marisk():
    """A small module circular: the general part from AT 1, the special part from BT 1."""
    return [heading("Rundschreiben 99/2099 (BA)"), heading("Inhalt", 2), element("AT 1 Vorbemerkung 3", page=2),
            heading("AT 1 Vorbemerkung", 3), element("1 Dieses Rundschreiben gibt einen Rahmen vor.", "list_item", 3),
            heading("AT 4 Allgemeine Anforderungen", 4), heading("AT 4.3 Internes Kontrollsystem", 4),
            heading("AT 4.3.4 Datenmanagement", 4), element("1 Daten sind zu verwalten.", "list_item", 4),
            element("BTO 1.1 Tz. 7: Die Bewertung von Sicherheiten.", page=4),
            heading("BT 1 Besondere Anforderungen", 5), element("1 Dieses Modul gilt für alle.", "list_item", 5),
            heading("BTO Anforderungen an die Ablauforganisation", 5), element("1 Einleitung zu BTO.", "list_item", 5),
            heading("BTO 1 Kreditgeschäft", 6), element("BTO 1.3 Verfahren zur Früherkennung von Risiken", page=6),
            element("1 Frühwarnindikatoren sind festzulegen.", "list_item", 6)]


def bait():
    """A small chapter circular: preliminary remarks, then chapters with unnumbered titles."""
    return [heading("Rundschreiben 99/2099 (BA)"), heading("Inhalt", 2),
            heading("I. Vorbemerkung", 3), element("1 Der Anwenderkreis ergibt sich aus AT 2.1 MaRisk.", "list_item", 3),
            heading("II. Anforderungen", 4), heading("IT-Strategie", 4),
            element("Die IT-Strategie ist festzulegen.", "list_item", 4, marker="1.1."),
            heading("Geeignete Vorkehrungen sind z. B.:", 4), element(" Prüfung der Eingabedaten", "list_item", 4),
            heading("IT-Governance", 5), element(" Penetrationstests", "list_item", 5),
            element("Die IT-Governance ist die Struktur.", "list_item", 5, marker="2.1."),
            heading("[aufgehoben]", 6), heading("Kritische Infrastrukturen", 6),
            table([["12.1.", "Dieses Kapitel richtet sich an KRITIS-Betreiber.", "Es ergänzt die Anforderungen."]], 6)]


def units(chunks):
    return {chunk.chunk_id.split("#", 1)[1].rsplit("#part-", 1)[0]: chunk for chunk in chunks}


# --- parsing: watermarks ------------------------------------------------------------------

# Is an Acrobat watermark form removed from the page and its content stream, and the rest kept?
@pytest.mark.parametrize("derotate", [True, False])
def test_watermark_removed(tmp_path, derotate):
    from compliance_search.ingestion.parsing.parser import prepare_pdf

    writer = PdfWriter()
    page = writer.add_blank_page(200, 200)
    form = DecodedStreamObject()
    form.set_data(b"BT /F1 40 Tf (ENTWURF) Tj ET")
    form.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                 NameObject("/BBox"): ArrayObject([]), NameObject("/PieceInfo"): DictionaryObject({
                     NameObject("/ADBE_CompoundType"): DictionaryObject({
                         NameObject("/Private"): NameObject("/Watermark"),
                         NameObject("/LastModified"): TextStringObject("D:20250417")})})})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject(
        {NameObject("/Fm0"): writer._add_object(form)})})
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    content = DecodedStreamObject()
    content.set_data(b"q 1 0 0 1 0 0 cm /Fm0 Do Q BT /F1 12 Tf 0 1 -1 0 10 10 Tm (Text) Tj "
                     b"(This sideways text exceeds the rotation detection threshold.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    source = tmp_path / "circular.pdf"
    with source.open("wb") as file:
        writer.write(file)

    original = source.read_bytes()
    prepared = prepare_pdf(source, tmp_path, derotate=derotate)
    copy = PdfReader(prepared)

    assert source.read_bytes() == original
    assert prepared.name == source.name
    assert copy.pages[0].rotation == (90 if derotate else 0)
    assert find_watermarked_pages(PdfReader(source)) == {1: ["/Fm0"]}
    assert find_watermarked_pages(copy) == {}
    assert b"Do" not in copy.pages[0].get_contents().get_data()
    assert b"(Text) Tj" in copy.pages[0].get_contents().get_data()


# Has the VAIT a watermark on every page, and none of the other circulars?
def test_real_watermarks():
    folder = REPOSITORY_ROOT / "docs" / "analysis" / "unlabled-pdfs" / "circular"
    if not folder.exists():
        pytest.skip("circular PDFs not in docs/analysis")

    counts = {path.stem: len(find_watermarked_pages(PdfReader(path))) for path in sorted(folder.glob("*.pdf"))}

    assert counts == {"RS-05-2023-BA_EN": 0, "RS-06-2024-BA_DE": 0, "RS-10-2017-BA_DE": 0, "RS-10-2017-BA_EN": 0,
                      "RS-10-2018-VA_DE": 40}


# --- module circulars (MaRisk) ------------------------------------------------------------

# Does every module with text become a unit, under the modules above it, with a key the grader reads?
def test_module_units():
    chunks = chunk_elements(marisk(), metadata("MaRisk"))

    found = units(chunks)
    assert list(found) == ["module#AT_1", "module#AT_4.3.4", "module#BT_1", "module#BT_1_BTO", "module#BTO_1.3"]
    assert found["module#AT_4.3.4"].headings == ["AT 4 Allgemeine Anforderungen", "AT 4.3 Internes Kontrollsystem"]
    assert found["module#AT_4.3.4"].title == "Datenmanagement"
    assert found["module#BTO_1.3"].headings == ["BT 1 Besondere Anforderungen",
                                                "BTO Anforderungen an die Ablauforganisation", "BTO 1 Kreditgeschäft"]
    assert [normalize_article("MaRisk", chunk.label) for chunk in chunks] == ["AT 1", "AT 4.3.4", "BT 1", "BT 1",
                                                                              "BTO 1.3"]


# Does a cross reference "BTO 1.1 Tz. 7: …" stay text, while the heading "BTO 1.3 …" labelled text starts a module?
def test_module_heading_or_reference():
    trace = trace_elements(marisk(), metadata("MaRisk"))

    rows = {row.text: row for row in trace.elements}
    assert rows["BTO 1.1 Tz. 7: Die Bewertung von Sicherheiten."].unit_keys == ["module#AT_4.3.4"]
    assert "module_heading_as_text" in rows["BTO 1.3 Verfahren zur Früherkennung von Risiken"].decisions
    assert rows["AT 1 Vorbemerkung 3"].section == "contents"


# Is a running page header dropped, but a sub-heading that recurs at other places kept?
def test_repeated_page_header_dropped():
    elements = marisk()[:4] + [heading("BaFin", page, top=548) for page in (3, 4, 5)] + [
        heading("Taking ESG risks into account", 3, top=380), element("ESG text one.", page=3),
        heading("Taking ESG risks into account", 4, top=200), element("ESG text two.", page=4),
        heading("Taking ESG risks into account", 5, top=90), element("ESG text three.", page=5)]

    trace = trace_elements(elements, metadata("MaRisk", "EN"))

    reasons = [(row.text, row.drop_reason) for row in trace.elements if row.text in ("BaFin", "Taking ESG risks into account")]
    assert [reason for _, reason in reasons] == ["running page header (repeated on every page)"] * 3 + [None] * 3
    assert "Taking ESG risks into account\n\nESG text one." in trace.chunks[0].text


# --- chapter circulars (BAIT, VAIT) -------------------------------------------------------

# Does every chapter become a unit with its unnumbered heading as title and a key the grader reads?
def test_chapter_units():
    chunks = chunk_elements(bait(), metadata("BAIT"))

    assert [(chunk.label, chunk.title) for chunk in chunks] == [
        ("Chapter 1", "IT-Strategie"), ("Chapter 2", "IT-Governance"), ("Chapter 12", "Kritische Infrastrukturen")]
    assert chunks[0].chunk_id == "RS-99-2099-BA_DE#chapter#01#part-001"
    assert chunks[0].headings == ["II. Anforderungen"]
    assert [normalize_article("BAIT", chunk.label) for chunk in chunks] == ["ch:1", "ch:2", "ch:12"]


# Do a heading ending in ":" and the text between a title and its first paragraph stay in the chapter before?
def test_chapter_body():
    chunks = chunk_elements(bait(), metadata("BAIT"))

    assert chunks[0].text == ("1.1. Die IT-Strategie ist festzulegen.\n\nGeeignete Vorkehrungen sind z. B.:\n\n"
                              "- Prüfung der Eingabedaten\n\n- Penetrationstests")
    assert chunks[1].text == "2.1. Die IT-Governance ist die Struktur."


# Is a layout table read row by row: number cell joined, a repeated cell kept once?
def test_layout_table_row():
    assert layout_row(["10.1.", "Ziele sind zu definieren.", "Ziele sind zu definieren."]) == [
        "10.1. Ziele sind zu definieren."]
    assert layout_row(["4.9. Ein Programm ist festzulegen.", "Das Programm sollte  Aspekte  berücksichtigen."]) == [
        "4.9. Ein Programm ist festzulegen.", "Das Programm sollte - Aspekte - berücksichtigen."]
    assert layout_row(["", "", "Fortsetzung der Erläuterung."]) == ["Fortsetzung der Erläuterung."]


# Are the preliminary remarks and the "[aufgehoben]" heading left out of the units?
def test_chapter_sections():
    trace = trace_elements(bait(), metadata("BAIT"))

    rows = {row.text: row for row in trace.elements}
    assert rows["1 Der Anwenderkreis ergibt sich aus AT 2.1 MaRisk."].section == "preliminary_remarks"
    assert rows["1 Der Anwenderkreis ergibt sich aus AT 2.1 MaRisk."].unit_keys == []
    assert rows["[aufgehoben]"].decisions == ["repealed_chapter_heading"]


# --- metadata and viewer ------------------------------------------------------------------

# Are doc type, family, date, language and title read from page 1 and the id?
@pytest.mark.parametrize("document_id, lines, family, version_date, title", [
    ("RS-10-2017-BA_DE", ["Rundschreiben 10/2017 (BA) in der Fassung vom 16.12.2024",
                          "Bankaufsichtliche Anforderungen an die IT (BAIT)"], "BAIT", "2024-12-16",
     "Bankaufsichtliche Anforderungen an die IT (BAIT) – Rundschreiben 10/2017 (BA)"),
    ("RS-10-2017-BA_EN", ["Circular 10/2017 (BA) in the version of 16 December 2024",
                          "Supervisory Requirements for IT in Financial Institutions (BAIT)"], "BAIT", "2024-12-16",
     "Supervisory Requirements for IT in Financial Institutions (BAIT) – Circular 10/2017 (BA)"),
    ("RS-06-2024-BA_DE", ["Rundschreiben 06/2024 (BA)", "Mindestanforderungen an das Risikomanagement - MaRisk",
                          "29.05.2024"], "MaRisk", "2024-05-29",
     "Mindestanforderungen an das Risikomanagement - MaRisk – Rundschreiben 06/2024 (BA)"),
])
def test_circular_metadata(document_id, lines, family, version_date, title):
    inferred = infer_metadata(document_id, [element(line) for line in lines])

    assert inferred == {"id": document_id, "family_id": family, "version_date": version_date,
                        "language": document_id[-2:], "doc_type": "circular", "title": title}


# Is a circular known by its reference on page 1, also without an RS id, and are symbol bullets cleaned?
def test_circular_doc_type_and_bullets():
    lines = [element("Rundschreiben 10/2018 (VA) in der Fassung vom 03.03.2022 Versicherungsaufsichtliche "
                     "Anforderungen an die IT (VAIT)")]

    assert infer_doc_type(lines, "vait") == "circular"
    assert infer_metadata("vait", lines)["family_id"] == "VAIT"
    assert clean(" Schwachstellenscans") == "- Schwachstellenscans"


# Do module and chapter chunks get their own filter group in the viewer?
def test_viewer_category_for_circulars():
    module = chunk_elements(marisk(), metadata("MaRisk"))[0]
    chapter = chunk_elements(bait(), metadata("BAIT"))[0]

    assert (category(module, "AT 1"), category(chapter, "ch:1")) == ("module", "chapter")


# --- real documents (skipped if the Docling output is not in out/) ---------------------

# Unit labels with a first chunk: MaRisk modules with text (the group texts under BTO and BTR count as BT 1),
# BAIT chapters 1–10 and 12 (11 is repealed), VAIT chapters 1–11
BAIT_CHAPTERS = [f"Chapter {number}" for number in (*range(1, 11), 12)]


@pytest.mark.parametrize("document_id, unit_count, first, last", [
    ("RS-06-2024-BA_DE", 68, "AT 1", "BT 3.2"),
    ("RS-05-2023-BA_EN", 67, "AT 1", "BT 3.2"),
    ("RS-10-2017-BA_DE", 11, "Chapter 1", "Chapter 12"),
    ("RS-10-2017-BA_EN", 11, "Chapter 1", "Chapter 12"),
    ("RS-10-2018-VA_DE", 11, "Chapter 1", "Chapter 11"),
])
def test_real_circular(document_id, unit_count, first, last):
    path = PARSED_FOLDER / "docling" / "circular" / document_id / "elements.jsonl"
    if not path.exists():
        pytest.skip(f"Docling output of {document_id} not in out/")
    elements = read_elements(path)

    chunks = chunk_elements(elements, infer_metadata(document_id, elements))

    labels = [chunk.label for chunk in chunks if chunk.chunk_part == 1]
    assert (len(labels), labels[0], labels[-1]) == (unit_count, first, last)
    assert find_problems(chunks) == []
    if document_id.startswith("RS-10-2017"):
        assert labels == BAIT_CHAPTERS
    if document_id.startswith("RS-06"):
        assert "BTO 1.3.1" in labels and "BTR 5" in labels
