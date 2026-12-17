"""Manual check of the system prompt with real LLM calls (DEL-110, DEL-111)."""

from compliance_search.clients.clients_config import load_llm_settings
from compliance_search.clients.openai.general_openai_api import OpenAIResponseError, create_openai_client
from compliance_search.clients.openai.llm_api import send_messages
from compliance_search.models import Chunk
from compliance_search.query.answer.answer_pipeline import ANSWER_FORMAT, parse_answer
from compliance_search.query.retrieval.prompt_builder import build_messages

# One example chunk (DORA Article 26) so the check runs without retrieval.
TLPT_CHUNK = Chunk(
    chunk_id="32022R2554_EN#article#026#part-001",
    document_id="32022R2554_EN",
    family_id="32022R2554",
    version="2022-12-14",
    language="EN",
    doc_type="regulation",
    unit_type="article",
    label="Article 26",
    title="Advanced testing of ICT tools, systems and processes based on TLPT",
    headings=[],
    page_start=46,
    page_end=46,
    text=(
        "Financial entities, other than entities referred to in Article 16(1), "
        "shall carry out at least every 3 years advanced testing by means of TLPT."
    ),
    embedding_text="Regulation (EU) 2022/2554 | Article 26\n",
    chunker_version="test",
    text_hash="",
)

# (question, should the model refuse?)
TEST_CASES = [
    ("How often must financial entities carry out TLPT?", False),  # answerable, English
    ("Wie oft muss ein TLPT durchgeführt werden?", False),         # answerable, German
    ("What is the capital requirement for crypto exchanges?", True),  # not in the passage
]


def check_answer(raw_answer: str, should_refuse: bool) -> str:
    """Return OK or a short reason why the answer does not meet the rules."""
    try:
        answer = parse_answer(raw_answer, [TLPT_CHUNK])
    except OpenAIResponseError as error:
        return f"FAIL: {error}"
    if should_refuse != (not answer.citations):
        return "FAIL: unexpected refusal or unsupported answer"
    return "OK"


def main() -> None:
    settings = load_llm_settings()
    with create_openai_client() as client:
        for question, should_refuse in TEST_CASES:
            messages = build_messages(question, [TLPT_CHUNK])
            raw_answer = send_messages(client, settings, messages, ANSWER_FORMAT)
            print(f"\nQuestion: {question}")
            print(f"Answer:   {raw_answer}")
            print(f"Result:   {check_answer(raw_answer, should_refuse)}")


if __name__ == "__main__":
    main()
