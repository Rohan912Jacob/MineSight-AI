"""Run with python -m evaluation.check_rankings after wiring both hooks."""
from unittest.mock import patch
from decimal import Decimal

from src.company_rankings import parse_ranking, resolve_product_reply, company_ranking


def check(ok, label):
    if not ok:
        raise AssertionError(label)
    print("PASS", label)


def main():
    from src.company_search import ask, catalogue
    from src.conversation_state import ConversationState, resolve_conversation, update_clarification_state
    from src.index_manager import load_combined_index
    vectors, metadata = load_combined_index()
    docs = catalogue(metadata)

    def chat(*questions):
        state = ConversationState()
        messages = []
        for q in questions:
            resolved = resolve_conversation(q, messages, docs, state)
            messages.append(dict(role="user",content=q))
            answer = ask(resolved, None, vectors, metadata, docs)
            update_clarification_state(state,resolved,answer)
            messages.append(dict(role="assistant",content=answer["answer"],
                                 resolved_query=resolved,result=answer))
        return answer

    def verify(result, first, tag):
        rows = result.get("records",[])
        check(result.get("route") == "structured_analytics"
              and result.get("intent") == "ranking" and result.get("engine") == "sqlite"
              and len(rows) == 2 and all(r["operation"] == "Group" for r in rows)
              and rows[0]["company"] == first
              and {r["company"]:r["value"] for r in rows}
              == {"Rio Tinto":Decimal("883"),"BHP":Decimal("2016.7")}
              and "Fortescue" in result["missing_companies"], tag)

    with patch("src.company_search.try_intelligent_route",side_effect=AssertionError("Unexpected LLM route")), \
         patch("src.company_search.retrieve",side_effect=AssertionError("Unexpected retrieval")):
        verify(chat("Who had the lowest copper output in 2025?"),"Rio Tinto","33")
        verify(chat("Rank the companies by 2025 copper production from highest to lowest."),"BHP","36")
        verify(chat("Rank companies by copper production in 2025 from lowest to highest."),"Rio Tinto","ascending")
        q = "Which company had the highest production in 2025?"
        r = chat(q)
        check(r.get("route")=="clarification" and "commodity" in r["answer"].lower(),"80")
        verify(chat(q,"copper"),"BHP","80 then copper")
        verify(chat(q,"yes","copper"),"BHP","80 then ambiguous reply")
        verify(chat("Which company produced the most copper?","2025"),"BHP","period reply")
        verify(chat("Which company had the lowest production?","copper","2025"),"Rio Tinto","two missing fields")
        check(resolve_product_reply("What is BHP's copper guidance?",[dict(role="assistant",result=r)]) is None,"topic switch")
        combined = chat("Which company produced the most combined ore by weight?")
        check("twice" in combined["answer"] and not combined.get("records"),"81 double-counting warning")
        for text in ["Rank BHP copper operations in FY25.", "Which miner had the highest copper growth in 2025?",
                     "Which company had the highest Q4 copper production in 2025?",
                     "Which company produced the most copper in 2030?",
                     "Which company had the highest copper and nickel production in 2025?"]:
            check(parse_ranking(text) is None,"fallthrough: "+text)


if __name__ == "__main__":
    main()
