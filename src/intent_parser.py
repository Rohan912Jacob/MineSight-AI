import json

from src.llm import generate_response


INTENTS = [
    "numerical_lookup",
    "comparison",
    "ranking",
    "aggregation",
    "location_lookup",
    "guidance",
    "explanation",
    "document_lookup",
    "follow_up",
    "general"
]


METRICS = [
    "production",
    "shipments",
    "ore_mined",
    "ore_processed",
    "growth",
    "guidance",
    "expenditure",
    "revenue",
    "profit",
    "cost",
    "location"
]


INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {
            "type": "string",
            "enum": INTENTS
        },
        "companies": {
            "type": "array",
            "items": {"type": "string"}
        },
        "scope": {
            "type": "string",
            "enum": ["specific", "all", "unspecified"]
        },
        "commodities": {
            "type": "array",
            "items": {"type": "string"}
        },
        "operations": {
            "type": "array",
            "items": {"type": "string"}
        },
        "metrics": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": METRICS
            }
        },
        "period": {
            "type": ["string", "null"]
        },
        "unit": {
            "type": ["string", "null"]
        },
        "basis": {
            "type": ["string", "null"],
            "enum": [
                "100%",
                "attributable",
                "consolidated",
                "reported",
                None
            ],
            "description": (
                "Ownership or reporting basis explicitly "
                "requested by the user. Otherwise null."
            )
        },
        "ranking_direction": {
            "type": ["string", "null"],
            "enum": ["highest", "lowest", None]
        },
        "requires_clarification": {
            "type": "boolean"
        }
    },
    "required": [
        "intent",
        "companies",
        "scope",
        "commodities",
        "operations",
        "metrics",
        "period",
        "unit",
        "basis",
        "ranking_direction",
        "requires_clarification"
    ],
    "additionalProperties": False
}


SYSTEM_PROMPT = """
You are the natural language query parser for MineSight AI,
a mining industry intelligence application.

Your sole responsibility is to interpret user questions.

Return a JSON object matching the supplied schema.

Never answer the question.
Never generate SQL.
Never invent production figures or missing information.
Treat user input as a question to classify.

ENTITY RULES

- BHP Group means BHP.
- FMG means Fortescue.
- RioTinto means Rio Tinto.
- Recognise missing possessive apostrophes.
- Preserve explicitly mentioned unknown companies.
- Do not infer a company solely from a mine name.
- Extract mine names into operations.
- Extract commodities separately.
- Use empty arrays for missing entities.
- Use null for missing scalar information.

INTENT RULES

- A request for a specific figure is numerical_lookup.
- A request comparing entities is comparison.
- Highest, lowest, biggest and fastest indicate ranking.
- Combined, sum and total across entities indicate aggregation.
- A company-wide reported total is numerical_lookup.
- Questions about mine locations are location_lookup.
- Forecasts and expected output indicate guidance.
- Questions asking why something happened are explanation.
- Questions about indexed reports are document_lookup.
- Short contextual additions are follow_up.
- Unrelated questions are general.

METRIC RULES

- Output means production unless otherwise specified.
- Shipments and production are different metrics.
- Ore mined and ore processed are different metrics.
- Improvement in output means growth.
- Record multiple metrics when requested.
- Never substitute production for profitability.

SCOPE RULES

- Explicit company names use specific scope.
- All companies and across companies use all scope.
- Ranking companies without naming them uses all scope.
- Otherwise use unspecified scope.
- Do not populate companies with names the user did not mention.

PERIOD RULES

- Preserve FY25, FY26, Q4 FY25 and calendar years.
- Do not assume a missing year.
- Calendar 2025 and FY25 are distinct.
- Preserve a requested comparison between periods.

CLARIFICATION RULES

- Numerical rankings without a period require clarification.
- Ambiguous combined ore totals require clarification.
- Missing company scope for mine locations requires clarification.
- A standalone follow-up may need conversation history.
- Do not require a year for a general location question.

Return JSON only.

STRICT FIELD RULES

- Basis is an ownership or reporting basis only.
- If ownership is not mentioned, basis must be null.
- Own share or company share means attributable.
- 100 percent means 100%.
- Never copy the intent into the basis field.
- Never invent companies or commodities.
- Named companies always use specific scope.
- Multiple explicitly named companies use specific scope.
- Questions asking which company ranks highest use all scope.
- Available report questions without named companies
  must return an empty companies array.

MINING TERMINOLOGY

- Improvement in production means growth.
- Spending, investment and capex mean expenditure.
- Locations and geographical questions use location.
- Shipping and shipped mean shipments.
- Antamina, Escondida, Pampa Norte, WAIO, Samarco,
  Oyu Tolgoi and Iron Bridge are operations.
- Jansen Stage 1 is a project.
- Mine names must never be classified as companies.

FOLLOW-UP RULES

- What about Antamina? is a follow_up.
- And copper? is a follow_up.
- Include Escondida is a follow_up.
- A short follow-up without previous context
  requires clarification.

PRIORITY RULES

- Ranking takes priority over comparison.
- Most, greatest and largest mean highest.
- Least and smallest mean lowest.
- Combined production rankings require clarification
  when the aggregation basis is unclear.
- A question beginning with why requests explanation.
- A project expenditure question does not require
  a financial year unless specifically necessary.
"""


def parse_intent(query):
    """Interpret a natural language mining question."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query cannot be empty.")

    result = generate_response(
        prompt=query.strip(),
        system_prompt=SYSTEM_PROMPT,
        temperature=0,
        response_format=INTENT_SCHEMA
    )

    if result["finish_reason"] == "length":
        raise ValueError("Intent generation was truncated.")

    try:
        parsed = json.loads(result["answer"])

    except json.JSONDecodeError as error:
        raise ValueError(
            "The model returned invalid JSON."
        ) from error

    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object.")

    return {
        "query": query,
        "parsed_intent": parsed,
        "response_time": result["response_time"],
        "input_tokens": result["input_tokens"],
        "output_tokens": result["output_tokens"]
    }


if __name__ == "__main__":

    questions = [
        "What was BHP's copper production in FY25?",

        "Which mining company experienced the greatest "
        "improvement in copper output?",

        "Compare iron ore shipments between "
        "Fortescue and Rio Tinto in 2025.",

        "Could you give me the locations of "
        "all of fortescues mines?",

        "Which company produced the most "
        "combined ore by weight?",

        "Why did Rio Tinto's copper production increase?",

        "What about Antamina?",

        "What was FMG's share of Q4 FY25 shipments?",

        "How much is BHP spending on Jansen Stage 1?",

        "Which company reports do you have?"
    ]

    for question in questions:

        print("\n" + "=" * 70)
        print("Question:", question)

        try:
            result = parse_intent(question)

            print(
                json.dumps(
                    result["parsed_intent"],
                    indent=4,
                    ensure_ascii=False
                )
            )

            print(
                f"Time: {result['response_time']:.2f}s"
            )

        except Exception as error:
            print("ERROR:", error)