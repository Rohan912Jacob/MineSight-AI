import re

from dataclasses import dataclass, field

from src.query_router import normalise_query
from src.ore_scope import resolve
from src.location_lookup import location_request
from src.company_rankings import resolve_product_reply

@dataclass
class ConversationState:

    original_question: str = ""
    resolved_question: str = ""
    companies: list[str] = field(default_factory=list)
    intent: str = ""
    pending_clarification: str = ""
    pending_question: str = ""
    pending_type: str = ""

    def reset(self):
        self.original_question = ""
        self.resolved_question = ""
        self.companies = []
        self.intent = ""
        self.pending_clarification = ""
        self.pending_question = ""
        self.pending_type = ""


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

def resolve_pending_clarification(query, state):

    text = normalise_query(query)

    original = state.pending_question

    if not original:
        return None

    # Cancel an unfinished request
    if text in {
        "cancel",
        "never mind",
        "forget it",
        "start over"
    }:
        state.reset()
        return None

    # Percentage versus absolute growth
    if state.pending_type == "growth_measure":

        percentage_terms = {
            "percentage",
            "percentage growth",
            "percent",
            "growth rate",
            "relative",
            "first",
            "first one",
            "1"
        }

        absolute_terms = {
            "absolute",
            "absolute increase",
            "tonnes",
            "tonnage",
            "kt",
            "mt",
            "second",
            "second one",
            "2"
        }

        if text in percentage_terms or query.strip() == "%":

            state.reset()

            return (
                original.rstrip("?.")
                + " measured as percentage growth?"
            )

        if text in absolute_terms:

            state.reset()

            return (
                original.rstrip("?.")
                + " measured as absolute increase in tonnes?"
            )

        if text in {
            "yes",
            "yeah",
            "ok",
            "okay",
            "all",
            "all companies",
            "all of them"
        }:
            return original

    # Missing reporting period
    if state.pending_type == "reporting_period":

        match = re.fullmatch(
            r"(?:(?:use|in|for) )?(?:the )?(?:annual )?"
            r"((?:q[1-4] )?(?:fy ?(?:20)?\d{2}|20\d{2}))"
            r"(?: figures?| data| results?)?(?: and show the (?:leader|winner))?(?: please)?",
            text
        )

        if match:

            period = match.group(1).upper()

            period = re.sub(
                r"FY\s+",
                "FY",
                period
            )

            state.reset()

            return (
                original.rstrip("?.").replace(", ", " ")
                + f" in {period}?"
            )

        if text in {"yes", "ok", "all"}:
            return original

    # Allow a completely new question
    state.pending_question = ""
    state.pending_type = ""

    return None

def resolve_conversation(query, messages, docs, state):

    from src.company_search import company_names
    # A reset with a new question takes precedence over pending clarifications.
    reset = re.fullmatch(
        r"(?:forget (?:the |those )?(?:production numbers|previous question|previous topic|that)|"
        r"new (?:topic|question)|start over)[.,:!?]+\s*(.+)", query.strip(), re.I | re.S
    )
    if reset:
        state.reset()
        messages = []
        query = reset[1].strip()

    pending_result = resolve_pending_clarification(
        query,
        state
    )

    if pending_result is not None:

        state.original_question = query
        state.companies = company_names(pending_result, docs)
        state.resolved_question = pending_result

        return pending_result
        # Phase 8.12D — Resolve missing ranking commodity

    product_reply = resolve_product_reply(
        query,
        messages
    )

    if product_reply is not None:

        state.reset()

        state.original_question = query

        state.resolved_question = product_reply

        state.intent = "ranking"

        return product_reply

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

def update_clarification_state(
    state,
    resolved_query,
    result
):

    answer = result.get("answer", "").lower()

    if (
        "percentage growth" in answer
        and "absolute increase" in answer
        and "?" in answer
    ):

        state.pending_question = resolved_query
        state.pending_type = "growth_measure"

    elif (
        result.get("clarification_type") == "reporting_period"
        or ("which reporting period" in answer and "?" in answer)
    ):

        state.pending_question = resolved_query
        state.pending_type = "reporting_period"

    else:

        state.pending_question = ""
        state.pending_type = ""