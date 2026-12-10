"""The grader's key function, for the chunker and the verification tools.

normalize_article turns a chunk label ("Article 5", "Annex III") into the key
the grader matches on, or None if it cannot read the label. It lives in the
grader's own file evals/student_kit/keys.py, which is not part of the backend
package, so it is loaded from the repository here. Production code (the nightly
sync, the API) does not import this module.
"""
import sys

from compliance_search.ingestion.local_output import REPOSITORY_ROOT

sys.path.insert(0, str(REPOSITORY_ROOT / "evals" / "student_kit"))
from keys import normalize_article  # noqa: E402

__all__ = ["normalize_article"]
