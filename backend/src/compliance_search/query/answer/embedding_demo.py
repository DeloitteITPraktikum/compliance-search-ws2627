"""Terminal demo that displays the question embedding with example sources."""

from compliance_search.models import AskResponse, Citation, RetrievedPassage
from compliance_search.query.question.question_retrieval import retrieve_question
from compliance_search.clients.openai.embedding_api import create_embedding
from compliance_search.clients.openai.general_openai_api import create_openai_client


def answer_question(question: str) -> AskResponse:
    """Show the question vector in the response format used by the API."""
    client = create_openai_client()
    vector = create_embedding(client, question)

    return AskResponse(
        answer=f"Embedding für die Frage wurde erstellt und lautet {vector} ({len(vector)} Dimensionen).",
        citations=[
            Citation(
                document_id="32022R2554_EN",
                version="2022-12-14",
                article="Article 26(1)",
                page=46,
                quote="shall carry out at least every 3 years advanced testing by means of TLPT",
            )
        ],
        retrieved=[RetrievedPassage(document_id="32022R2554_EN", article="Article 26")],
    )


def answer_from_terminal() -> tuple[str, AskResponse]:
    """Read a question from the terminal and run the embedding demo."""
    language, request = retrieve_question()
    return language, answer_question(request.question)


if __name__ == "__main__":
    language, response = answer_from_terminal()
    print(f"\nLanguage: {language}")
    print(f"Answer: {response.answer}")
