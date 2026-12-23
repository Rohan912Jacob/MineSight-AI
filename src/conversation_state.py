import re

from dataclasses import dataclass, field

from src.query_router import normalise_query
from src.ore_scope import resolve
from src.location_lookup import location_request


@dataclass
class ConversationState:

    original_question: str = ""
    resolved_question: str = ""
    companies: list[str] = field(default_factory=list)
    intent: str = ""
    pending_clarification: str = ""

    def reset(self):
        self.original_question = ""
        self.resolved_question = ""
        self.companies = []
        self.intent = ""
        self.pending_clarification = ""


ALL_COMPANY_TERMS = {
    "all",
    "all companies",
    "all of them",
    "everyone",
    "all three",
    "every company",
    "all available companies",
    "all indexed companies",
}


def available_companies(docs):
    return sorted({
        doc["company"]
        for doc in docs.values()
    })


def identify_intent(query):

    if location_request(query):
        return "location_lookup"

    return "general"


def resolve_conversation(query, messages, docs, state):

    from src.company_search import company_names

    text = normalise_query(query)

    companies = company_names(query, docs)

    available = available_companies(docs)

    is_all = text in ALL_COMPANY_TERMS

    company_only = (
        len(companies) == 1
        and text == normalise_query(companies[0])
    )

    # Continue an existing location request
    if state.intent == "location_lookup":

        if is_all or company_only:

            selected = available if is_all else companies

            state.companies = selected

            state.pending_clarification = ""

            state.resolved_question = (
            "Where are the mines of "
            + " and ".join(selected)
            + " located?"
        )

            return state.resolved_question

        if (
            state.pending_clarification == "company"
            and text in {"yes", "ok", "okay"}
        ):
            return state.original_question

    # Start a new location request
    if location_request(query):

        state.reset()

        state.intent = "location_lookup"

        state.original_question = query

        if re.search(
            r"\b(all companies|every company|all three)\b",
            text
        ):
            companies = available

            query = (
                "Where are the mines of "
                + " and ".join(companies)
                + " located?"
            )

        state.companies = companies

        if not companies:
            state.pending_clarification = "company"

        state.resolved_question = query

        return query

    # Preserve existing routing for other questions
    state.reset()

    resolved = resolve(query, messages, docs)

    state.original_question = query

    state.resolved_question = resolved

    state.companies = company_names(resolved, docs)

    state.intent = identify_intent(resolved)

    return resolved