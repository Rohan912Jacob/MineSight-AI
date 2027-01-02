"""Local welcome messages and company shortcuts for the Streamlit chat."""
import re

EXAMPLES = {
    "BHP": ["What was BHP's copper production in FY25?",
            "Rank BHP's copper operations by production in FY25.",
            "How much is BHP spending on Jansen Stage 1?"],
    "Fortescue": ["What was FMG's share of Q4 FY25 shipments?",
                  "How much iron ore did FMG process during FY25?"],
    "Rio Tinto": ["What was Rio Tinto's copper production in 2025?",
                  "What drove the increase in Rio Tinto's copper production?"],
}


def welcome(query, docs, messages, state):
    text = re.sub(r"[.!?,]+$", "", " ".join(query.casefold().split())).strip()
    names = sorted({doc["company"] for doc in docs.values()})
    if text in {"hello", "hi", "hey", "hello there", "hi there", "help",
                "good morning", "good afternoon", "good evening", "what can you do"}:
        choices = [EXAMPLES[n][0] for n in names if n in EXAMPLES][:3]
        return ("Hi! I’m MineSight AI. I can compare production, explain changes "
                "and find figures in your mining reports.\n\n"
                "Choose a question below or type a company name to get started.",
                choices or ["Which company reports do you have?"])
    if (state.pending_question or state.pending_clarification or state.intent=="location_lookup"
            or any(m.get("role")=="assistant" and "shortcuts" not in m for m in messages)):
        return None
    aliases = {"fmg":"fortescue", "rio":"rio tinto", "riotinto":"rio tinto", "bhp group":"bhp"}
    for name in names:
        if name.casefold() == aliases.get(text,text):
            titles = sorted({d["title"] for d in docs.values() if d["company"]==name})
            return (f"**{name}** · " + " · ".join(titles) + "\n\nWhat would you like to explore?",
                    EXAMPLES.get(name, ["Which company reports do you have?"]))
    return None
