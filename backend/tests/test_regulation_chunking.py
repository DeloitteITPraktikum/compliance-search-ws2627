"""Check regulation boundaries, citations and consolidated versions."""

from collections import Counter

import pytest

from compliance_search.ingestion.local_output import PARSED_FOLDER
from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.verification.check_chunks import find_problems
from compliance_search.ingestion.chunking.chunker import chunk_elements
from compliance_search.ingestion.chunking.chunk_documents import read_elements
from compliance_search.ingestion.chunking.metadata import infer_metadata


def element(text, label="text", page=1, marker=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    return result


def metadata(doc_type, language="EN"):
    return {"id": f"39999R0001_{language}", "family_id": "39999R0001", "version_date": "2024-01-01",
            "language": language, "doc_type": doc_type, "title": "Regulation (EU) 9999/1"}


def regulation_en(articles, after=()):
    """An English regulation of the Parliament and Council, signature on page 2, `after` from page 3."""
    return [element("REGULATION (EU) 9999/1 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL", "section_header"),
            element("THE EUROPEAN PARLIAMENT AND THE COUNCIL OF THE EUROPEAN UNION,"), element("Whereas:"),
            element("It is necessary.", "list_item", marker="(1)"),
            element("HAVE ADOPTED THIS REGULATION:"), *articles,
            element("This Regulation shall be binding in its entirety and directly applicable in all Member States.",
                    page=2),
            element("Done at Strasbourg, 14 December 2022.", page=2), *after]


def delegated_de(articles, after=()):
    """A German delegated regulation of the Commission, signature on page 2, `after` from page 3."""
    return [element("DELEGIERTE VERORDNUNG (EU) 9999/1 DER KOMMISSION", "section_header"),
            element("DIE EUROPÄISCHE KOMMISSION —"), element("in Erwägung nachstehender Gründe:"),
            element("Es ist notwendig.", "list_item", marker="(1)"),
            element("HAT FOLGENDE VERORDNUNG ERLASSEN:"), *articles,
            element("Diese Verordnung ist in allen ihren Teilen verbindlich und gilt unmittelbar in jedem Mitgliedstaat.",
                    page=2),
            element("Brüssel, den 13. März 2024", page=2), *after]


def article(number, title, word="Article"):
    return [element(f"{word} {number}", "section_header"), element(title, "section_header"),
            element(f"Text of {word.lower()} {number}.")]


def signature_page():
    return [element("For the European Parliament", page=3), element("The President", page=3)]


def headings(chunks):
    return {chunk.label: chunk.headings for chunk in chunks if chunk.unit_type == "article"}


def keys(chunks):
    return [normalize_article(chunk.family_id, chunk.label) for chunk in chunks]


# --- regulation (Parliament and Council) ---------------------------------------------------

# Does CHAPTER I + its title + SECTION 1 right after "HAVE ADOPTED" frame Article 1?
def test_regulation_chapter_before_article_one():
    articles = [element("CHAPTER I", "section_header"), element("General provisions", "section_header"),
                element("SECTION 1", "section_header"), element("Scope", "section_header"), *article(1, "Subject matter")]

    chunks = chunk_elements(regulation_en(articles), metadata("regulation"))

    assert headings(chunks) == {"Article 1": ["CHAPTER I – General provisions", "SECTION 1 – Scope"]}
    assert keys(chunks) == ["recital:1", "art:1"]


# Does a signature page after the binding clause stay out of the chunks (no fake Annex I)?
def test_regulation_signature_page_is_no_annex():
    chunks = chunk_elements(regulation_en(article(1, "Scope"), after=signature_page()), metadata("regulation"))

    assert keys(chunks) == ["recital:1", "art:1"]


# Are explicit ANNEX I to ANNEX XIII headings all captured?
def test_regulation_explicit_annexes():
    numerals = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII"]
    annexes = [part for number, numeral in enumerate(numerals, start=3)
               for part in (element(f"ANNEX {numeral}", "section_header", number), element("Content.", page=number))]

    chunks = chunk_elements(regulation_en(article(1, "Scope"), after=annexes), metadata("regulation"))

    assert [key for key in keys(chunks) if key.startswith("annex:")] == [f"annex:{numeral}" for numeral in numerals]


# Does a German regulation (DAS EUROPÄISCHE PARLAMENT …, "in allen Teilen") give its KAPITEL and Artikel?
def test_regulation_german():
    elements = [element("VERORDNUNG (EU) 9999/1 DES EUROPÄISCHEN PARLAMENTS UND DES RATES", "section_header"),
                element("DAS EUROPÄISCHE PARLAMENT UND DER RAT DER EUROPÄISCHEN UNION —"),
                element("in Erwägung nachstehender Gründe:"), element("Es ist notwendig.", "list_item", marker="(1)"),
                element("HABEN FOLGENDE VERORDNUNG ERLASSEN:"), element("KAPITEL I", "section_header"),
                element("Allgemeine Bestimmungen", "section_header"), *article(1, "Gegenstand", "Artikel"),
                element("Diese Verordnung ist in allen Teilen verbindlich und gilt unmittelbar in jedem Mitgliedstaat.",
                        page=2),
                element("Geschehen zu Straßburg am 14. Dezember 2022.", page=2), *signature_page()]

    chunks = chunk_elements(elements, metadata("regulation", "DE"))

    assert keys(chunks) == ["recital:1", "art:1"]
    assert headings(chunks) == {"Article 1": ["KAPITEL I – Allgemeine Bestimmungen"]}  # labels are English


# --- delegated regulation (Commission) ---------------------------------------------------------

# Does TITLE → CHAPTER → Section nest, and does a new TITLE drop the old CHAPTER and Section?
def test_delegated_title_chapter_section():
    articles = [element("TITLE I", "section_header"), element("GENERAL PRINCIPLE", "section_header"),
                *article(1, "Overall risk profile"),
                element("TITLE II", "section_header"), element("CHAPTER I", "section_header"),
                element("Security policies", "section_header"), element("Section 1", "section_header"),
                *article(2, "General elements"),
                element("TITLE III", "section_header"), *article(3, "Entry into force")]
    elements = [element("COMMISSION DELEGATED REGULATION (EU) 9999/1", "section_header"),
                element("THE EUROPEAN COMMISSION,"), element("HAS ADOPTED THIS REGULATION:"), *articles,
                element("This Regulation shall be binding in its entirety.", page=2)]

    chunks = chunk_elements(elements, metadata("delegated_regulation"))

    assert headings(chunks) == {
        "Article 1": ["TITLE I – GENERAL PRINCIPLE"],
        "Article 2": ["TITLE II", "CHAPTER I – Security policies", "Section 1"],
        "Article 3": ["TITLE III"],
    }


# Do "KAPITEL I Allgemeines" on one line and a chapter title labelled as text both become the heading?
def test_delegated_german_heading_titles():
    articles = [element("KAPITEL I Allgemeine Bestimmungen", "section_header"), *article(1, "Gegenstand", "Artikel"),
                element("KAPITEL II", "section_header"), element("Schlussbestimmungen"),
                *article(2, "Inkrafttreten", "Artikel")]

    chunks = chunk_elements(delegated_de(articles, after=signature_page()), metadata("delegated_regulation", "DE"))

    assert headings(chunks) == {"Article 1": ["KAPITEL I – Allgemeine Bestimmungen"],
                                "Article 2": ["KAPITEL II – Schlussbestimmungen"]}
    assert keys(chunks) == ["recital:1", "art:1", "art:2"]  # no Annex I from the signature page


# Is a letter-spaced heading "C H A P T E R I" read as CHAPTER I?
def test_letter_spaced_grouping_heading():
    articles = [element("C H A P T E R I", "section_header"), element("Scope", "section_header"), *article(1, "Scope")]

    chunks = chunk_elements(regulation_en(articles), metadata("regulation"))

    assert headings(chunks) == {"Article 1": ["CHAPTER I – Scope"]}


# Does a page after the signature become Annex I only in an implementing regulation?
@pytest.mark.parametrize("doc_type, expected", [("implementing_regulation", ["annex:I"]),
                                                 ("delegated_regulation", [])])
def test_pages_after_signature_only_annex_for_implementing(doc_type, expected):
    after = [element("Template B_01.01 – Entities", "section_header", 3), element("Instructions.", page=3)]

    chunks = chunk_elements(delegated_de(article(1, "Gegenstand", "Artikel"), after), metadata(doc_type, "DE"))

    assert [key for key in keys(chunks) if key.startswith("annex:")] == expected


# --- metadata ----------------------------------------------------------------------------------

# Is the doc type read from the header, EN and DE?
@pytest.mark.parametrize("header, citations, doc_type, title", [
    ("COMMISSION IMPLEMENTING REGULATION (EU) 2024/2956", "THE EUROPEAN COMMISSION,",
     "implementing_regulation", "Implementing Regulation (EU) 2024/2956"),
    ("DURCHFÜHRUNGSVERORDNUNG (EU) 2025/302 DER KOMMISSION", "DIE EUROPÄISCHE KOMMISSION —",
     "implementing_regulation", "Durchführungsverordnung (EU) 2025/302"),
    ("COMMISSION DELEGATED REGULATION (EU) 2025/301 of 23 October 2024", "THE EUROPEAN COMMISSION,",
     "delegated_regulation", "Delegated Regulation (EU) 2025/301"),
    ("DELEGIERTE VERORDNUNG (EU) 2024/1772 DER KOMMISSION", "DIE EUROPÄISCHE KOMMISSION —",
     "delegated_regulation", "Delegierte Verordnung (EU) 2024/1772"),
    ("REGULATION (EU) 2022/2554 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL of 14 December 2022",
     "THE EUROPEAN PARLIAMENT AND THE COUNCIL OF THE EUROPEAN UNION,", "regulation", "Regulation (EU) 2022/2554"),
    ("VERORDNUNG (EU) 2022/2554 DES EUROPÄISCHEN PARLAMENTS UND DES RATES",
     "DAS EUROPÄISCHE PARLAMENT UND DER RAT DER EUROPÄISCHEN UNION —", "regulation", "Verordnung (EU) 2022/2554"),
])
def test_infer_doc_type(header, citations, doc_type, title):
    elements = [element(header, "section_header"), element(citations)]

    metadata_ = infer_metadata("39999R0001_EN", elements)

    assert (metadata_["doc_type"], metadata_["title"]) == (doc_type, title)


# Is the adoption date read from the end of the title line ("… of 23 October 2024")?
def test_version_date_in_title_line():
    elements = [element("COMMISSION DELEGATED REGULATION (EU) 2025/301 of 23 October 2024", "section_header")]

    assert infer_metadata("32025R0301_EN", elements)["version_date"] == "2024-10-23"


# --- real documents (Docling output in out/parsed/docling/) ---------------------------------------

def real(doc_type, document_id):
    return PARSED_FOLDER / "docling" / doc_type / document_id / "elements.jsonl"


def real_chunks(path):
    elements = read_elements(path)
    return chunk_elements(elements, infer_metadata(path.parent.name, elements))


def unit_keys(chunks):
    return Counter(normalize_article(chunk.family_id, chunk.label).split(":")[0] for chunk in chunks if chunk.chunk_part == 1)


def annex_keys(chunks):
    return {key for key in keys(chunks) if key.startswith("annex:")}


REAL_DOCUMENTS = [
    # doc type, id, recitals, articles, annexes
    ("delegated_regulation", "32025R0301_EN", 9, 7, set()),
    ("delegated_regulation", "32024R1772_DE", 18, 13, set()),
    ("delegated_regulation", "32024R1774_EN", 30, 42, set()),
    ("regulation", "32022R2554_EN", 106, 64, set()),
    ("regulation", "32024R1689_EN", 180, 113,
     {f"annex:{numeral}" for numeral in ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII")}),
]


# Do real delegated regulations and regulations give their recitals, articles and annexes, with no problems?
@pytest.mark.parametrize("doc_type, document_id, recitals, articles, annexes", REAL_DOCUMENTS)
def test_real_document(doc_type, document_id, recitals, articles, annexes):
    path = real(doc_type, document_id)
    if not path.exists():
        pytest.skip(f"Docling output of {document_id} not in out/")

    chunks = real_chunks(path)

    assert chunks[0].doc_type == doc_type
    assert (unit_keys(chunks)["recital"], unit_keys(chunks)["art"], annex_keys(chunks)) == (recitals, articles, annexes)
    assert find_problems(chunks) == []


# --- consolidated texts (EUR-Lex) -------------------------------------------------------------------

def notice(language="EN", amendments=True):
    """Page 1 of a consolidated text: the notice, the base act title and, optionally, the list of amending acts."""
    if language == "DE":
        result = [element("Dieser Text dient lediglich zu Informationszwecken und hat keine Rechtswirkung."),
                  element("►B VERORDNUNG (EU) 2024/1689 DES EUROPÄISCHEN PARLAMENTS UND DES RATES", "section_header"),
                  element("vom 13. Juni 2024")]
        amended = [element("Berichtigt durch:"), element("►C1 Berichtigung, ABl. L 90802 vom 9.10.2025", "list_item")]
    else:
        result = [element("This text is meant purely as a documentation tool and has no legal effect."),
                  element("►B REGULATION (EU) 2023/1114 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL", "section_header"),
                  element("of 31 May 2023")]
        # Mentions of headings inside the list must not start the enacting terms
        amended = [element("Amended by:", "section_header"),
                   element("►M1 Regulation (EU) 2023/2869 amending Article 1 and TITLE I", "list_item"),
                   element("Corrected by:", "section_header"), element("►C1 Corrigendum, OJ L 90275", "list_item")]
    # page 2 repeats the base act title under a marker
    return [*result, *(amended if amendments else []), element("▼B", "section_header", 2),
            element("REGULATION (EU) 2023/1114 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL", "section_header", 2)]


def consolidated(language="EN"):
    return {"id": "02023R1114-20240109_EN", "family_id": "32023R1114", "version_date": "2024-01-09",
            "language": language, "doc_type": "consolidated", "title": "Regulation (EU) 2023/1114"}


def all_text(chunks):
    return "\n".join(chunk.embedding_text for chunk in chunks)


@pytest.mark.parametrize("extracted, expected", [
    ("Zum Kauf dieser Krypto\u00ad werte.", "Zum Kauf dieser Kryptowerte."),
    ("Gemäß Ta\u00ad belle 2 wird ein Risiko\u00ad gewicht von 20 % zugewiesen.",
     "Gemäß Tabelle 2 wird ein Risikogewicht von 20 % zugewiesen."),
    ("Risi\u00ad\nkopositionen mit einer ur\u00ad  sprünglichen Laufzeit",
     "Risikopositionen mit einer ursprünglichen Laufzeit"),
    ("Krypto\u00adwerte und E-Geld-Token", "Kryptowerte und E-Geld-Token"),
    ("Zwischen- oder Abschlussbericht nach 14 Kalendertagen",
     "Zwischen- oder Abschlussbericht nach 14 Kalendertagen"),
])
def test_soft_hyphens_in_citations_and_embeddings(extracted, expected):
    elements = [*notice("DE"), element("Artikel 13", "section_header"),
                element("Widerrufsrecht", "section_header"), element(extracted)]

    chunk, = chunk_elements(elements, consolidated("DE"))

    assert chunk.text == expected
    assert chunk.embedding_text.endswith("\n" + expected)


# Are the notice and the "Amended by:" / "Corrected by:" list skipped, with or without that list?
@pytest.mark.parametrize("amendments", [True, False])
def test_consolidated_notice_and_amendments_skipped(amendments):
    elements = [*notice(amendments=amendments), element("TITLE I", "section_header", 2),
                element("SUBJECT MATTER", "section_header", 2), *article(1, "Subject matter")]

    chunks = chunk_elements(elements, consolidated())

    assert keys(chunks) == ["art:1"]
    assert headings(chunks) == {"Article 1": ["TITLE I – SUBJECT MATTER"]}
    assert "documentation tool" not in all_text(chunks) and "Corrigendum" not in all_text(chunks)


# Are the markers ▼B, ▼M17, ►M9 … ◄ and the running header removed, and a marker between "Article N" and its title skipped?
def test_consolidated_amendment_markers_and_running_header():
    elements = [*notice(), element("▼M9 CHAPTER I", "section_header"), element("▼M9", "section_header"),
                element("General provisions", "section_header"),
                element("Article 5", "section_header"), element("▼M17", "section_header"),
                element("Exposure value", "section_header"),
                element("1. The ►M17 exposure value ◄ of an asset ►C2 item ◄."),
                element("▼B"), element("02023R1114 — EN — 09.01.2024 — 001.003 — 13"),
                element("2. More text ▼M1 here."),
                element("▼M9 Article 8a", "section_header"), element("Inserted article", "section_header"),
                element("Text ►B of article ◄ 8a."), element("___________")]

    chunks = chunk_elements(elements, consolidated())

    assert [(chunk.label, chunk.title) for chunk in chunks] == [("Article 5", "Exposure value"),
                                                                ("Article 8a", "Inserted article")]
    assert headings(chunks)["Article 5"] == ["CHAPTER I – General provisions"]
    assert chunks[0].text == "1. The exposure value of an asset item.\n\n2. More text here."
    assert chunks[1].text == "Text of article 8a."
    assert keys(chunks) == ["art:5", "art:8a"]
    assert find_problems(chunks) == []


# Does the five-level hierarchy PART → TITLE → CHAPTER → Section → Sub-section nest, and does a new level drop the deeper ones?
def test_consolidated_five_grouping_levels():
    elements = [*notice(), element("PART ONE", "section_header"), element("GENERAL PROVISIONS", "section_header"),
                element("TITLE I", "section_header"), element("SCOPE", "section_header"),
                element("CHAPTER 2", "section_header"), element("Standardised approach", "section_header"),
                element("S e c t i o n 3", "section_header"), element("Recognition of ratings", "section_header"),
                element("S u b - S e c t i o n 1", "text"), element("Recognition of ECAIs", "section_header"),
                *article(135, "Use of credit assessments"),
                element("Subsection 2", "section_header"), element("Mapping", "section_header"),
                *article(136, "Mapping of credit assessments"),
                element("PART SEVEN A", "section_header"), element("REPORTING REQUIREMENTS", "section_header"),
                *article(430, "Reporting")]

    chunks = chunk_elements(elements, consolidated())

    assert headings(chunks) == {
        "Article 135": ["PART ONE – GENERAL PROVISIONS", "TITLE I – SCOPE", "CHAPTER 2 – Standardised approach",
                        "Section 3 – Recognition of ratings", "Sub-Section 1 – Recognition of ECAIs"],
        "Article 136": ["PART ONE – GENERAL PROVISIONS", "TITLE I – SCOPE", "CHAPTER 2 – Standardised approach",
                        "Section 3 – Recognition of ratings", "Subsection 2 – Mapping"],
        "Article 430": ["PART SEVEN A – REPORTING REQUIREMENTS"],
    }


# Do the German levels TEIL 1 → TITEL → KAPITEL → Abschnitt → Unterabschnitt nest, with "Berichtigt durch:" skipped?
def test_consolidated_german_levels():
    elements = [*notice("DE"), element("TEIL 1", "section_header"), element("ALLGEMEINE BESTIMMUNGEN", "section_header"),
                element("TITEL I", "section_header"), element("KAPITEL 1", "section_header"),
                element("Abschnitt 1", "section_header"), element("Unterabschnitt 1 Allgemeines", "section_header"),
                *article(1, "Anwendungsbereich", "Artikel"),
                element("TEIL 7a", "section_header"), *article(430, "Meldepflichten", "Artikel")]

    chunks = chunk_elements(elements, consolidated("DE"))

    assert headings(chunks) == {
        "Article 1": ["TEIL 1 – ALLGEMEINE BESTIMMUNGEN", "TITEL I", "KAPITEL 1", "Abschnitt 1",
                      "Unterabschnitt 1 – Allgemeines"],
        "Article 430": ["TEIL 7a"],
    }


# Do the binding clause stay out, and ANNEX headings start the annexes (no final formula needed)?
def test_consolidated_binding_clause_and_annexes():
    elements = [*notice(), element("CHAPTER I", "section_header"), *article(1, "Scope"),
                element("This Regulation shall be binding in its entirety and directly applicable in all Member States."),
                element("▼B ANNEX I", "section_header", 3), element("Disclosure items", "section_header", 3),
                element("Item 1.", page=3), element("ANNEX II", "section_header", 4), element("Item 2.", page=4)]

    chunks = chunk_elements(elements, consolidated())

    assert keys(chunks) == ["art:1", "annex:I", "annex:II"]
    assert "binding" not in all_text(chunks)
    assert chunks[1].headings == ["ANNEX I – Disclosure items"]


# Does "Article 38 Investment of the reserve of assets" in one heading give the article and its title?
def test_article_heading_with_title_in_one_element():
    elements = [*notice(), element("TITLE I", "section_header"),
                element("Article 38 Investment of the reserve of assets", "section_header"),
                element("Issuers may invest.")]

    chunks = chunk_elements(elements, consolidated())

    assert [(chunk.label, chunk.title, chunk.text) for chunk in chunks] == [
        ("Article 38", "Investment of the reserve of assets", "Issuers may invest.")]


# Does a table inside an article become Markdown rows of that article (CRR Article 116, Table 2)?
def test_table_inside_article():
    table = {"label": "table", "page": 1, "pages": [1], "text": "",
             "rows": [["Credit quality step", "1", "2"], ["Risk weight", "20 %", "50 %"]]}
    elements = [*notice(), element("CHAPTER I", "section_header"), *article(116, "Exposures to PSEs"), table]

    chunks = chunk_elements(elements, consolidated())

    assert chunks[0].text.endswith("| Credit quality step | 1 | 2 |\n|---|---|---|\n| Risk weight | 20 % | 50 % |")


# Is a consolidated text known by its notice or its id, and is its metadata read from the id and the notice?
@pytest.mark.parametrize("document_id, notice_language, expected", [
    ("02023R1114-20240109_EN", "EN", ("32023R1114", "2024-01-09", "EN", "Regulation (EU) 2023/1114")),
    ("02024R1689-20240712_DE", "DE", ("32024R1689", "2024-07-12", "DE", "Verordnung (EU) 2024/1689")),
    ("some_upload", "EN", ("some", "", "EN", "Regulation (EU) 2023/1114")),
])
def test_consolidated_metadata(document_id, notice_language, expected):
    metadata_ = infer_metadata(document_id, notice(notice_language))

    assert metadata_["doc_type"] == "consolidated"
    assert (metadata_["family_id"], metadata_["version_date"], metadata_["language"], metadata_["title"]) == expected


# Are directives and "No 575/2013" read as the title of the base act?
@pytest.mark.parametrize("title_line, title", [
    ("►B DIRECTIVE 2013/36/EU OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL", "Directive 2013/36/EU"),
    ("►B ►M9 REGULATION (EU) No 575/2013 OF THE EUROPEAN PARLIAMENT", "Regulation (EU) No 575/2013"),
    ("►B RICHTLINIE 2013/36/EU DES EUROPÄISCHEN PARLAMENTS UND DES RATES", "Richtlinie 2013/36/EU"),
])
def test_consolidated_title(title_line, title):
    elements = [element("This text is meant purely as a documentation tool and has no legal effect."),
                element(title_line, "section_header")]

    assert infer_metadata("02013L0036-20260111_EN", elements)["title"] == title


# Do real consolidated texts give their articles and annexes, with no leftover marker and no problems?
REAL_CONSOLIDATED = [
    # id, articles, annexes, deepest heading level
    ("02024R1689-20240712_DE", 113, 13, 2),
    ("02023R1114-20240109_EN", 150, 6, 2),
    ("02023R1114-20240109_DE", 150, 6, 2),
    ("02013L0036-20260111_EN", 189, 2, 4),
]


@pytest.mark.parametrize("document_id, articles, annexes, depth", REAL_CONSOLIDATED)
def test_real_consolidated_document(document_id, articles, annexes, depth):
    path = real("consolidated", document_id)
    if not path.exists():
        pytest.skip(f"Docling output of {document_id} not in out/")

    chunks = real_chunks(path)

    assert chunks[0].doc_type == "consolidated"
    assert (unit_keys(chunks)["art"], len(annex_keys(chunks))) == (articles, annexes)
    assert max(len(chunk.headings) for chunk in chunks if chunk.unit_type == "article") == depth
    assert find_problems(chunks) == []


def test_long_article_preserves_text_and_metadata_up_to_the_next_article():
    # Unique, unbroken input makes each overlap unambiguous (no whitespace trimming).
    text = "".join(f"term{i:04d}" for i in range(1300))
    source = regulation_en([
        element("Article 1", "section_header"), element("Scope", "section_header"),
        element(text), element("Article 2", "section_header", page=2),
        element("Duration", "section_header", page=2), element("One day.", page=2),
    ])
    info = metadata("regulation")

    recital, *parts, last = chunk_elements(source, info)

    assert (recital.label, recital.text) == ("Recital 1", "It is necessary.")
    assert (last.label, last.text) == ("Article 2", "One day.")
    assert len(parts) >= 3
    for chunk in [recital, *parts, last]:
        assert (chunk.document_id, chunk.language) == (info["id"], "EN")
        page = 2 if chunk is last else 1
        assert (chunk.page_start, chunk.page_end) == (page, page)
        assert len(chunk.embedding_text) <= 4000

    rebuilt = parts[0].text
    for number, chunk in enumerate(parts, 1):
        assert (chunk.unit_type, chunk.label) == ("article", "Article 1")
        assert (chunk.chunk_part, chunk.chunk_count) == (number, len(parts))
        if number > 1:
            assert chunk.text[:400] == rebuilt[-400:]
            assert len(chunk.text) > 400
            rebuilt += chunk.text[400:]
    assert rebuilt == text


def test_each_generated_chunk_is_stored_with_its_own_embedding_and_metadata(
    fake_chunk_database, fake_embedding_client
):
    from compliance_search.ingestion.indexing import store_chunks

    info = metadata("regulation")
    source = regulation_en([*article(1, "Scope"), *article(2, "Duration")])
    chunks = chunk_elements(source, info)
    database = fake_chunk_database(documents={info["id"]: "active"})

    report = store_chunks.update_all_chunks(None, "https://example.invalid", fake_embedding_client, chunks)

    assert [chunk.label for chunk in chunks] == ["Recital 1", "Article 1", "Article 2"]
    assert report["chunks_stored"] == len(chunks)
    fake_embedding_client.embeddings.create.assert_called_once()
    assert fake_embedding_client.embeddings.create.call_args.kwargs["input"] == [
        chunk.embedding_text for chunk in chunks
    ]
    rows = [row for batch in database.saved_batches for row in batch]
    assert rows == [
        {**chunk.model_dump(), "embedding_vector": [float(index)]}
        for index, chunk in enumerate(chunks, 1)
    ]
