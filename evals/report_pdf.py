"""Render a grader report as a PDF: overview first, then the questions that need a look.

This module only lays out the report. grade_authenticated.py creates and stores it.
"""
import unicodedata

from fpdf import FPDF
from fpdf.enums import TableBordersLayout, XPos, YPos
from fpdf.fonts import FontFace

FONT = "Helvetica"  # built into every PDF reader, so no font file is needed
FONT_ENCODING = "cp1252"
# Characters of legal texts that the built-in font lacks.
REPLACEMENTS = str.maketrans({"≥": ">=", "≤": "<=", "≠": "!=", "−": "-", "‑": "-", "→": "->", "\u00ad": None})

INK = (31, 41, 55)
MUTED = (107, 114, 128)
DELOITTE_GREEN = (134, 188, 37)  # #86BC25, for areas and lines
ACCENT = (38, 137, 13)  # #26890D, the darker Deloitte green, readable as text on white
LIGHT = (243, 246, 238)
RED = (180, 35, 24)
WHITE = (255, 255, 255)

WEAK_SHARE = 0.6  # the same limit as the score check in evaluate_compliance_search.yml

# Metric, label and best value. A judge score goes up to 2, all others up to 1.
TILES = [
    ("judge", "Judge (0 bis 2)", 2),
    ("citation_recall", "Zitat-Recall", 1),
    ("citation_precision", "Zitat-Präzision", 1),
    ("must_contain", "Pflichtfakten", 1),
    ("recall@5", "Recall@5", 1),
    ("mrr", "MRR", 1),
    ("abstain", "Ablehnung richtig", 1),
    ("currency", "Quellen aktuell", 1),
]
TABLE_METRICS = [
    ("judge", "Judge", 2),
    ("citation_recall", "Zitat-\nRecall", 1),
    ("citation_precision", "Zitat-\nPräz.", 1),
    ("must_contain", "Pflicht-\nfakten", 1),
    ("recall@5", "Recall@5", 1),
    ("abstain", "Ablehn.", 1),
    ("currency", "Aktuell", 1),
]
# Shown settings of backend_config.py by the start of their name, so new ones appear by themselves.
# The two lists are the two columns. CHUNK_ and CHUNKER_ leave out the table name CHUNKS_TABLE.
CONFIG_COLUMNS = [
    [
        ("Sprachmodell", ("DEFAULT_LLM_MODEL", "DEFAULT_LLM_REASONING_EFFORT")),
        ("Retrieval", ("RETRIEVAL_",)),
        ("Chunking", ("CHUNKER_", "CHUNK_")),
    ],
    [
        ("Docling", ("DOCLING_",)),
    ],
]
# Metric, worst acceptable value and the reason shown when a question falls below it.
PROBLEM_RULES = [
    ("judge", 2, "Antwort laut Judge nicht vollständig richtig"),
    ("citation_recall", 1, "Relevante Quelle nicht zitiert"),
    ("must_contain", 1, "Pflichtfakt fehlt in der Antwort"),
    ("abstain", 1, "Zu Unrecht abgelehnt oder nicht abgelehnt"),
    ("currency", 1, "Quelle nicht aktuell"),
    ("premise_caught", 1, "Prämisse der Frage falsch behandelt"),
]


def problems_of(item):
    """Reasons why a question needs a look; empty if it is fine."""
    if item.get("error"):
        return [f"Anfrage fehlgeschlagen: {item['error']}"]
    reasons = [
        reason for metric, minimum, reason in PROBLEM_RULES
        if item.get(metric) is not None and item[metric] < minimum
    ]
    if item.get("distractor_taken"):
        reasons.append("Naheliegende falsche Antwort übernommen")
    return reasons


def format_score(value):
    return "–" if value is None else f"{value:.2f}".replace(".", ",")


def printable(text):
    """Replace what the built-in font cannot show; a character without a substitute becomes a question mark."""
    result = []
    for character in text.translate(REPLACEMENTS):
        try:
            character.encode(FONT_ENCODING)
        except UnicodeEncodeError:
            character = unicodedata.normalize("NFKD", character)
        result.append(character)
    return "".join(result).encode(FONT_ENCODING, "replace").decode(FONT_ENCODING)


def is_weak(value, best):
    return value is not None and value / best < WEAK_SHARE


class ReportPdf(FPDF):
    """An A4 page with the report title and page number in the footer."""

    def __init__(self, title):
        super().__init__(format="A4")
        self.report_title = title
        self.core_fonts_encoding = FONT_ENCODING
        self.set_title(title)
        self.set_margins(18, 18)
        self.c_margin = 0  # start text on the same line as tables and tiles
        self.set_auto_page_break(True, margin=20)
        self.add_page()

    def footer(self):
        self.set_y(-14)
        self.write_text(f"{self.report_title}  ·  Seite {self.page_no()} von {{nb}}", size=7.5, color=MUTED)

    def write_text(self, text, *, size=9, bold=False, color=INK):
        self.set_font(FONT, "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.52, printable(text), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def heading(self, text, *, needed_height=40):
        """Start a section, on a new page if the heading would stand alone at the bottom."""
        if self.will_page_break(needed_height):
            self.add_page()
        else:
            self.ln(6)
        self.write_text(text, size=13, bold=True, color=ACCENT)
        self.ln(2)

    def score_table(self, header, rows, widths):
        """Rows are lists of (text, is_weak). Weak cells are red and bold."""
        self.set_font(FONT, "", 7.5)
        self.set_text_color(*INK)
        self.set_draw_color(208, 208, 206)
        self.set_fill_color(*WHITE)
        with self.table(
            col_widths=widths, line_height=4.2, padding=1.2,
            borders_layout=TableBordersLayout.HORIZONTAL_LINES,
            headings_style=FontFace(emphasis="BOLD", color=INK, fill_color=DELOITTE_GREEN),
            text_align=("LEFT",) + ("CENTER",) * (len(widths) - 1),
        ) as table:
            table.row(header)
            for cells in rows:
                row = table.row()
                for text, weak in cells:
                    row.cell(printable(text), style=FontFace(emphasis="BOLD", color=RED) if weak else None)


def build_report_pdf(report, title, created_at, target):
    """Return the PDF bytes. `created_at` is a datetime with a time zone, `target` is lokal or web."""
    problems = [(item, reasons) for item in report["items"] if (reasons := problems_of(item))]
    pdf = ReportPdf(title)
    _add_header(pdf, report, title, created_at, target)
    _add_tiles(pdf, report, len(problems))
    _add_config(pdf, report["backend_config"])
    _add_levels(pdf, report["by_level"])
    _add_questions(pdf, report["items"])
    _add_problems(pdf, problems)
    return bytes(pdf.output())


def _add_header(pdf, report, title, created_at, target):
    pdf.write_text(title, size=20, bold=True, color=ACCENT)
    pdf.ln(1)
    offset = created_at.strftime("%z")
    pdf.write_text(
        f"{created_at:%d.%m.%Y, %H:%M} Uhr (UTC{offset[:3]}:{offset[3:5]})  ·  Grader: {report['grader']}",
        size=10, bold=True,
    )
    pdf.ln(0.5)
    pdf.write_text(
        f"Ziel: {target}  ·  Judge: {report['judge']}",
        size=8.5, color=MUTED,
    )
    pdf.ln(5)


def _add_tiles(pdf, report, problem_count):
    columns, gap, height = 4, 3, 19
    width = (pdf.epw - gap * (columns - 1)) / columns
    top = pdf.get_y()
    for index, (metric, label, best) in enumerate(TILES):
        x = pdf.l_margin + (index % columns) * (width + gap)
        y = top + (index // columns) * (height + gap)
        value = report["total"][metric]
        pdf.set_fill_color(*LIGHT)
        pdf.rect(x, y, width, height, style="F", round_corners=True, corner_radius=1.5)
        pdf.set_xy(x, y + 3)
        pdf.set_font(FONT, "B", 15)
        pdf.set_text_color(*(RED if is_weak(value, best) else INK))
        pdf.cell(width, 7, format_score(value), align="C")
        pdf.set_xy(x, y + 11)
        pdf.set_font(FONT, "", 7.5)
        pdf.set_text_color(*MUTED)
        pdf.cell(width, 4, label, align="C")
    pdf.set_xy(pdf.l_margin, top + 2 * (height + gap) + 1)
    pdf.write_text(
        f"{problem_count} von {len(report['items'])} Fragen mit Auffälligkeiten", size=10, bold=True,
    )
    pdf.write_text(
        "Bestwert ist 1, beim Judge 2. Rot und fett: unter "
        f"{format_score(WEAK_SHARE)}, beim Judge unter {format_score(WEAK_SHARE * 2)}. "
        "Ein Strich heißt, der Wert gilt hier nicht. "
        "Die Gesamtwerte enthalten keine Fragen der Level 10 und 11.",
        size=7.5, color=MUTED,
    )


def _add_config(pdf, config):
    pdf.heading("Backend-Config")
    column_width, name_width, line_height = pdf.epw / 2 + 3, 62, 4.6
    top = bottom = pdf.get_y()
    for column, groups in enumerate(CONFIG_COLUMNS):
        x, y = pdf.l_margin + column * column_width, top
        for group, prefixes in groups:
            pdf.set_xy(x, y)
            pdf.set_font(FONT, "B", 9)
            pdf.set_text_color(*INK)
            pdf.cell(0, 5.5, group)
            y += 5.5
            for name, value in config.items():
                if not name.startswith(prefixes):
                    continue
                pdf.set_xy(x, y)
                pdf.set_font(FONT, "", 8)
                pdf.set_text_color(*MUTED)
                pdf.cell(name_width, line_height, name)
                pdf.set_font(FONT, "B", 8)
                pdf.set_text_color(*INK)
                pdf.cell(0, line_height, printable(str(value)))
                y += line_height
            y += 2
        bottom = max(bottom, y)
    pdf.set_xy(pdf.l_margin, bottom - 2)


def _score_cells(scores):
    return [
        (format_score(scores[metric]), is_weak(scores[metric], best)) for metric, _, best in TABLE_METRICS
    ]


def _add_levels(pdf, by_level):
    pdf.heading("Werte pro Level")
    pdf.score_table(
        ["Level", "Fragen", *(label for _, label, _ in TABLE_METRICS)],
        [[(level, False), (str(scores["n"]), False), *_score_cells(scores)] for level, scores in by_level.items()],
        (20, 17, *[20] * len(TABLE_METRICS)),
    )


def _add_questions(pdf, items):
    pdf.heading("Alle Fragen")
    rows = []
    for item in items:
        weak = bool(problems_of(item))
        rows.append([
            (item["id"], False), (str(item["level"]), False), *_score_cells(item),
            ("prüfen" if weak else "ok", weak),
        ])
    pdf.score_table(
        ["Frage", "Level", *(label for _, label, _ in TABLE_METRICS), "Status"],
        rows, (17, 18, *[18] * len(TABLE_METRICS), 18),
    )


def _add_problems(pdf, problems):
    if not problems:
        pdf.heading("Auffällige Fragen")
        pdf.write_text("Keine. Alle Fragen haben in jedem geprüften Wert die volle Punktzahl.")
        return
    pdf.add_page()
    pdf.write_text("Auffällige Fragen", size=13, bold=True, color=ACCENT)
    for item, reasons in problems:
        if pdf.will_page_break(45):
            pdf.add_page()
        else:
            pdf.ln(4)
        pdf.set_draw_color(208, 208, 206)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(3)
        pdf.write_text(f"{item['id']}  ·  Level {item['level']}", size=10, bold=True, color=ACCENT)
        pdf.write_text("\n".join(f"• {reason}" for reason in reasons), size=8.5, bold=True, color=RED)
        citations = [
            f"{citation.get('document_id')}, {citation.get('article')}" for citation in item["citations"] or []
        ]
        for label, text in (
            ("Frage", item["question"]),
            ("Erwartete Antwort", item["expected_answer"]),
            ("Unsere Antwort", item["answer"] or "Keine Antwort"),
            ("Zitierte Quellen", "\n".join(dict.fromkeys(citations)) or "Keine"),
            ("Begründung des Judge", item.get("judge_reason")),
        ):
            if text:
                pdf.ln(1.5)
                pdf.write_text(label, size=7.5, bold=True, color=MUTED)
                pdf.write_text(text)
