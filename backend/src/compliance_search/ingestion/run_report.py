"""Failure reporting for the nightly pipeline and progress output for local runs."""
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

INDENT = " " * 8  # lines below a document line start under its id
LABELS_PER_ROW = 5


def record_failure(failures: Counter[str] | None, stage: str, document_id: str, error: Exception) -> None:
    """Log the document error and count it when running as part of a refresh."""
    print(f"ERROR: could not {stage} {document_id}: {error}")
    if failures is not None:
        failures[stage] += 1


@dataclass
class RunStats:
    """What the summary at the end of the run needs."""

    total: int  # number of PDFs in the run
    start: float = field(default_factory=time.perf_counter)
    failed: list[str] = field(default_factory=list)  # document ids


def print_start(pdf_files: list[Path], source_folder: Path, output_folder: Path, root: Path) -> None:
    """Print how many PDFs are parsed and from where to where (paths relative to root)."""
    print(f"Parsing {len(pdf_files)} PDFs")
    print(f"  from: {source_folder.relative_to(root)}")
    print(f"  to:   {output_folder.relative_to(root)}\n")


def print_document(run: RunStats, number: int, document_id: str, elements: list[dict], start: float) -> None:
    """Print one line with the counts and time for a document, then its element labels."""
    pages = max((element.get("page") or 0 for element in elements), default=0)
    seconds = time.perf_counter() - start
    print(f"{progress(run, number)} {document_id}  {pages} pages · {len(elements):,} elements  ({seconds:.1f} s)")
    _print_label_counts(elements)


def print_failure(run: RunStats, number: int, document_id: str, exc: Exception) -> None:
    """Print why a document failed and remember it for the summary."""
    run.failed.append(document_id)
    print(f"{progress(run, number)} {document_id}  FAILED: {type(exc).__name__}: {exc}")


def print_summary(run: RunStats) -> None:
    """Print the total time and how many documents worked or failed."""
    seconds = time.perf_counter() - run.start
    succeeded = run.total - len(run.failed)
    print(f"\nDone in {seconds:.1f} s: {succeeded} ok, {len(run.failed)} failed")
    if run.failed:
        print(f"  failed: {', '.join(run.failed)}")


def progress(run: RunStats, number: int) -> str:
    """Return e.g. "[ 7/13]", padded so all progress markers line up."""
    width = len(str(run.total))
    return f"[{number:>{width}}/{run.total}]"


def _print_label_counts(elements: list[dict]) -> None:
    """Print how many elements each Docling label got, largest first."""
    counts = Counter(element.get("label", "?") for element in elements)
    entries = [f"{label} {count}" for label, count in counts.most_common()]
    for row_start in range(0, len(entries), LABELS_PER_ROW):
        print(INDENT + " · ".join(entries[row_start:row_start + LABELS_PER_ROW]))
