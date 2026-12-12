"""Small scoped corpus. BM25-style scoring plus cosine over curated intent features."""
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from .optimizer import Contract


class Passage(Contract):
    tenant: str
    venue: str
    ref: str
    topic: str
    text: str
    active: bool = True


INTENTS = (
    {"cost", "spend", "expense", "cheapest", "economy"},
    {"reserve", "relief", "backup", "floater"},
    {"single", "only", "sole"},
    {"budget", "funding", "shortfall", "overrun"},
    {"capacity", "shortage", "understaffed", "headcount"},
)
QUERIES = {
    "min_cost": "lowest cost",
    "reserve": "reserve coverage",
    "only_feasible": "single feasible",
    "budget_gap": "budget shortfall",
    "staff_gap": "staff capacity shortage",
}


def corpus(actor, demo):
    source = Path(__file__).with_name("demo_playbooks.json") if demo else os.getenv("PLANNING_CORPUS")
    if not source:
        return []
    rows = json.loads(Path(source).read_text(encoding="utf-8"))
    return [Passage.model_validate(row) for row in rows
            if row.get("tenant") == actor.tenant and row.get("venue") == actor.venue
            and row.get("active", True) is True]


def words(text):
    return Counter(re.findall(r"[a-z]+", text.lower()))


def vector(tokens):
    return [int(bool(group.intersection(tokens))) for group in INTENTS]


def cosine(a, b):
    norm = math.sqrt(sum(a) * sum(b))
    return sum(x*y for x, y in zip(a, b)) / norm if norm else 0


def retrieve(actor, demo, query, hybrid=True):
    docs = corpus(actor, demo)
    if not docs:
        return []
    terms = words(query)
    chunks = [words(d.text) for d in docs]
    mean = sum(sum(c.values()) for c in chunks) / len(chunks) or 1
    df = Counter(term for c in chunks for term in c)
    ranked = []
    for doc, counts in zip(docs, chunks):
        length = sum(counts.values())
        lexical = sum(
            math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
            * counts[t] * 2.2 / (counts[t] + 1.2 * (0.25 + 0.75 * length / mean))
            for t in terms if counts[t]
        )
        score = lexical + (cosine(vector(terms), vector(counts)) if hybrid else 0)
        if score > 0:
            ranked.append((score, doc))
    return [doc for _, doc in sorted(ranked, key=lambda pair: -pair[0])[:5]]


def evidence(actor, demo, reason):
    ranked = retrieve(actor, demo, QUERIES[reason])
    for doc in ranked:
        if doc.topic == reason:
            return {"ref": doc.ref, "text": doc.text}
    return None
