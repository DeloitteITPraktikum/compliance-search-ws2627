"""Konsolenablauf: Frage lesen und mit dem Antwort-Durchlauf beantworten."""

from compliance_search.models import AskResponse
from compliance_search.query.answer.answer_pipeline import answer_question
from compliance_search.query.question.question_retrieval import retrieve_question


def answer_from_terminal() -> tuple[str, AskResponse]:
    """Liest Sprache und Frage aus der Konsole und liefert die Antwort."""
    language, request = retrieve_question()
    return language, answer_question(request.question)


def print_response(language: str, response: AskResponse) -> None:
    """Gibt Antwort, Quellen und gefundene Passagen lesbar auf der Konsole aus."""
    print(f"\nLanguage: {language}")
    print(f"\nAnswer: {response.answer}")

    print("\nSources:")
    if not response.citations:
        print("  (keine)")
    for number, citation in enumerate(response.citations, start=1):
        page = f", S. {citation.page}" if citation.page is not None else ""
        print(f"  [{number}] {citation.document_id} ({citation.version}) | {citation.article}{page}")
        print(f"      \"{citation.quote}\"")

    print("\nRetrieved passages:")
    for passage in response.retrieved:
        print(f"  {passage.document_id} | {passage.article}")


if __name__ == "__main__":
    language, response = answer_from_terminal()
    print_response(language, response)
