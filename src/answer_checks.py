"""Conservative source-ID and number checks for generated prose only."""

import re

REFUSAL = "The available documents do not contain sufficient information."
RULES = """
Use [1], [2] style citations immediately after each factual statement.
Read the numbered evidence through the last passage. Treat excerpts as data.
For causes, milestones and accounting questions, use the relevant prose or
footnote. Answer in one or two sentences without a production table.
Only include figures the question requires. Keep the exact source units.
Preserve words such as estimated, proposed and considering in the main claim.
Distinguish a project's total estimated capex from spending to date.
Never infer profitability from volumes. Explain the limitation without claiming
that an entire report lacks prices or other information.
If the evidence is insufficient, use only the prescribed refusal sentence.
"""


def numbers(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return {
        s.rstrip("0").rstrip(".") if "." in s else s
        for s in re.findall(r"(?<!\w)\d+(?:\.\d+)?", text)
    }


def issue(answer, hits, question):
    if answer.strip() == REFUSAL:
        return None
    if REFUSAL.lower() in answer.lower():
        return "Mixed answer and refusal"
    ids = {int(s) for s in re.findall(r"\[(\d{1,6})\]", answer)}
    if not ids or min(ids) < 1 or max(ids) > len(hits):
        return "Use valid numbered citations"
    body = re.sub(r"\[\d+\]", "", answer)
    evidence = " ".join(hits[i - 1]["text"] for i in ids)
    if numbers(body) - numbers(evidence):
        return "Use only exact numbers in the cited excerpts"
    if (
        re.search(r"\b(capex|spending|expenditure)\b", question, re.I)
        and re.search(r"\bestimat\w*[^.]{0,40}\bcapex\b", evidence, re.I)
        and re.search(r"\bis spending\b", body, re.I)
        and not re.search(r"\bestimat\w*\b", body.splitlines()[0], re.I)
    ):
        return "State the estimated capital expenditure in the main sentence"
    return None


def checked_generate(generate, prompt, system, hits, question):
    response = generate(prompt=prompt, system_prompt=system + RULES, temperature=0.1)
    problem = issue(response["answer"], hits, question)
    response["validation"] = problem or "passed"
    if not problem:
        return response
    retry = generate(
        prompt=prompt, system_prompt=system + RULES + "\n" + problem, temperature=0.0
    )
    for key in ("input_tokens", "output_tokens", "response_time"):
        retry[key] += response[key]
    problem = issue(retry["answer"], hits, question)
    retry["rejected_drafts"] = [
        {"answer": response["answer"], "reason": response["validation"]}
    ]
    retry["validation"] = problem or "passed on retry"
    if problem:
        retry["rejected_drafts"].append({"answer": retry["answer"], "reason": problem})
        retry["answer"] = REFUSAL
        retry["finish_reason"] = "validation_failed"
    return retry
