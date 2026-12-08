"""Manual check of the system prompt with real LLM calls (DEL-110)."""

import json

from compliance_search.query.answer.prompts import REFUSAL_DE, REFUSAL_EN, SYSTEM_PROMPT, build_user_message
from compliance_search.clients.clients_config import loadLlmSettings
from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.openai.llm_api import sendPrompt
from compliance_search.ingestion.models.chunks import Chunk

# One example chunk (DORA Article 26) so the check runs without retrieval.
TLPT_CHUNK = Chunk(
    chunk_id="32022R2554_EN#article#26#part-1",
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
    embedding_text="",
    chunker_version="3",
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
        answer = json.loads(raw_answer)
    except json.JSONDecodeError:
        return "FAIL: no valid JSON"

    refused = answer.get("answer") in (REFUSAL_EN, REFUSAL_DE) and not answer.get("sources")
    if should_refuse and not refused:
        return "FAIL: should refuse with the fixed sentence and empty sources"
    if not should_refuse and not answer.get("sources"):
        return "FAIL: answer without sources"
    return "OK"


def main() -> None:
    settings = loadLlmSettings()
    client = createOpenAIClient()

    for question, should_refuse in TEST_CASES:
        user_message = build_user_message(question, [TLPT_CHUNK])
        raw_answer = sendPrompt(client, settings, user_message, systemPrompt=SYSTEM_PROMPT)
        print(f"\nQuestion: {question}")
        print(f"Answer:   {raw_answer}")
        print(f"Result:   {check_answer(raw_answer, should_refuse)}")


if __name__ == "__main__":
    main()