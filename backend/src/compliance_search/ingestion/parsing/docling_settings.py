"""What Docling should read in a PDF and how accurately (step 2 of parser.py)."""
from dataclasses import dataclass

from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode

from compliance_search.backend_config import (
    DOCLING_DO_CELL_MATCHING,
    DOCLING_DO_FORMULA_ENRICHMENT,
    DOCLING_DO_OCR,
    DOCLING_DO_TABLE_STRUCTURE,
    DOCLING_IMAGES_SCALE,
    DOCLING_TABLE_MODE,
)


@dataclass
class DoclingSettings:
    """Docling settings for EU regulations (born-digital PDFs from EUR-Lex
    with a text layer and, in implementing regulations, long annex tables)."""

    # The text layer is exact. OCR would only cost time.
    do_ocr: bool = DOCLING_DO_OCR

    do_table_structure: bool = DOCLING_DO_TABLE_STRUCTURE

    # ACCURATE is slower than FAST, but keeps merged cells and long
    # multi-line cells (fill-in instructions) together much better.
    table_mode: str = DOCLING_TABLE_MODE

    # Take cell text from the PDF's text layer, not from the model's guess.
    do_cell_matching: bool = DOCLING_DO_CELL_MATCHING

    # Page image resolution for the layout and table models (1.0 = 72 dpi).
    # Raise to 1.5-2.0 for very dense tables (slower, more memory).
    images_scale: float = DOCLING_IMAGES_SCALE

    # Formula recognition (LaTeX) is off: the regulations rarely contain
    # formulas.
    do_formula_enrichment: bool = DOCLING_DO_FORMULA_ENRICHMENT

    def pipeline_options(self) -> PdfPipelineOptions:
        options = PdfPipelineOptions()
        options.do_ocr = self.do_ocr
        options.do_table_structure = self.do_table_structure
        options.table_structure_options.mode = TableFormerMode(self.table_mode)
        options.table_structure_options.do_cell_matching = self.do_cell_matching
        options.images_scale = self.images_scale
        options.do_formula_enrichment = self.do_formula_enrichment
        return options
