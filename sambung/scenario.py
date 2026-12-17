"""Sambung demo scenario: one customer incident, three agents, three days.

Every agent follows the same contract, enforced here in code:

1. SEARCH BEFORE SOLVING - context_search on the shared Meko datapack
   before asking the customer anything.
2. NEVER RE-ASK - facts another agent already learned are recalled,
   not re-collected. The run counts re-asks; the target is zero.
3. LEARN OUT LOUD - every new durable fact goes to memory_add, every
   turn to conversation_add_message with reasoning (the decision trace).
4. PROMOTE THE FIX - a verified resolution is promoted from private
   memory to the shared knowledge layer, so the next agent - on any
   channel, any shift - inherits it.

The agents are deterministic scripts (no LLM key needed to reproduce);
swap ``reply`` for a model call and the memory contract is unchanged.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .meko_client import flatten_search, hit_text

RUNBOOK = (
    "Runbook RB-114: after an API token rotation, invoice-sync webhooks keep "
    "signing with the old secret and fail with 401. Fix: re-register the "
    "webhook endpoint so it picks up the new secret, then replay the failed "
    "invoice events from the dead-letter queue. Verified on ArusLogistik, "
    "Dec 2026."
)


@dataclass
class Event:
    act: str
    agent: str
    kind: str          # search | recall | ask | learn | trace | promote | reply
    text: str
    detail: str = ""


@dataclass
class Run:
    events: list[Event] = field(default_factory=list)
    reasks: int = 0
    recall_hits: int = 0
    searches: int = 0
    memories_written: int = 0
    retrieved_chars: int = 0
    history_chars: int = 0     # everything a memory-less agent would re-read
    started: float = field(default_factory=time.time)

    def log(self, act, agent, kind, text, detail=""):
        self.events.append(Event(act, agent, kind, text, detail))
        self.history_chars += len(text) + len(detail)


class Agent:
    """One support agent on one channel, sharing one Meko datapack."""

    def __init__(self, meko, run: Run, name: str, channel: str):
        self.meko, self.run = meko, run
        self.name, self.channel = name, channel
        self.agent_id = f"sambung:{name.lower()}-{channel}"
        self.conversation_id: str | None = None

    def open(self, act: str, session: str, title: str):
        conv = self.meko.conversation_create(self.agent_id, session, title)
        self.conversation_id = conv.get("conversation_id") or conv.get("id")
        self.run.log(act, self.name, "trace",
                     f"{self.name} ({self.channel}) opens session '{title}'")

    def recall(self, act: str, query: str) -> list[str]:
        """Search shared memory BEFORE asking the customer anything."""
        self.run.searches += 1
        result = self.meko.context_search(query, self.agent_id, limit=5,
                                          conversation_id=self.conversation_id)
        hits = flatten_search(result)
        texts = [hit_text(h) for h in hits]
        self.run.retrieved_chars += sum(len(t) for t in texts)
        self.run.recall_hits += len(texts)
        self.run.log(act, self.name, "search",
                     f"context_search: {query!r} -> {len(texts)} hit(s)",
                     " | ".join(texts[:3]))
        self.last_hits = hits
        return texts

    def learn(self, act: str, fact: str) -> str:
        res = self.meko.memory_add(fact, self.agent_id, self.conversation_id)
        self.run.memories_written += 1
        self.run.log(act, self.name, "learn", f"memory_add: {fact}")
        if res.get("memory_id") or res.get("id"):
            return res.get("memory_id") or res["id"]
        results = res.get("results") or []
        return results[0].get("id", "") if results else ""

    def turn(self, act: str, customer: str, reply: str, reasoning: str,
             plan: list[str]):
        self.run.log(act, self.name, "reply", f"Customer: {customer}",
                     f"{self.name}: {reply}")
        if self.conversation_id:
            self.meko.conversation_add_message(
                self.conversation_id, self.agent_id, customer, reply,
                reasoning=reasoning, plan=plan)

    def ask(self, act: str, question: str, already_known: bool):
        """Asking for a fact memory already holds is the failure we count."""
        if already_known:
            self.run.reasks += 1
        self.run.log(act, self.name, "ask",
                     f"{self.name} asks: {question}",
                     "RE-ASK (memory already knew)" if already_known else "new fact")


def run_scenario(meko) -> Run:
    run = Run()
    meko.initialize()
    if hasattr(meko, "seed_knowledge"):        # simulator only; real Meko
        meko.seed_knowledge(RUNBOOK)           # gets the runbook uploaded

    # -- Act 1, Day 1: Rani on chat meets the problem first -------------
    rani = Agent(meko, run, "Rani", "chat")
    rani.open("Day 1 · chat", "sambung-act1", "ArusLogistik invoice sync")
    rani.recall("Day 1 · chat", "ArusLogistik invoice sync webhook failing")
    # A runbook hit is not customer knowledge; only memory counts here.
    known = [h for h in rani.last_hits if h.get("bucket") == "memory"]
    rani.ask("Day 1 · chat", "Which integration is failing, and since when?",
             already_known=bool(known))
    rani.turn("Day 1 · chat",
              "Invoice sync to our accounting system stopped Tuesday, right "
              "after we rotated the API token. Payroll closes Friday.",
              "Understood, Sari. I have logged the token-rotation timing and "
              "the Friday payroll deadline. A specialist will follow up; "
              "you will not need to repeat any of this.",
              reasoning="New incident. No prior memory. Capture durable facts "
                        "before closing the chat.",
              plan=["memory_add customer + incident facts",
                    "hand over via shared datapack"])
    rani.learn("Day 1 · chat",
               "Customer Sari at ArusLogistik (logistics SME, Jakarta) "
               "prefers WhatsApp updates in Bahasa Indonesia.")
    rani.learn("Day 1 · chat",
               "ArusLogistik invoice-sync webhooks fail since the API token "
               "rotation on Tuesday; payroll deadline Friday; manual CSV "
               "export is the current workaround.")

    # -- Act 2, Day 2: Bimo on email inherits Rani's memory ------------
    bimo = Agent(meko, run, "Bimo", "email")
    bimo.open("Day 2 · email", "sambung-act2", "ArusLogistik follow-up")
    recalled = bimo.recall("Day 2 · email",
                           "ArusLogistik invoice sync token rotation Sari")
    kb = bimo.meko.knowledgebase_search(
        "invoice sync webhook 401 after token rotation", bimo.agent_id,
        conversation_id=bimo.conversation_id)
    kb_hits = [hit_text(h) for h in flatten_search(kb)]
    run.log("Day 2 · email", "Bimo", "search",
            f"knowledgebase_search -> {len(kb_hits)} hit(s)",
            " | ".join(kb_hits[:2]))
    # Bimo asks nothing Rani already learned: channel, deadline, workaround.
    bimo.turn("Day 2 · email",
              "Any update? Still exporting CSVs by hand here.",
              "Sari, picking up from Rani's chat yesterday: invoice sync "
              "broke after Tuesday's token rotation and payroll closes "
              "Friday, so no need to re-explain. Runbook RB-114 matches "
              "exactly: re-registering the webhook endpoint now so it "
              "signs with the new secret, then replaying the failed "
              "invoice events. I will confirm on WhatsApp in Bahasa "
              "Indonesia, as you prefer.",
              reasoning="Recalled customer, incident, deadline and channel "
                        "preference from shared memory; matched RB-114 in "
                        "the knowledge base. Zero re-asks.",
              plan=["re-register webhook endpoint",
                    "replay dead-letter invoice events",
                    "promote verified fix to shared knowledge"])
    fix_id = bimo.learn(
        "Day 2 · email",
        "FIXED ArusLogistik invoice sync: re-registered the webhook "
        "endpoint after token rotation (RB-114) and replayed dead-letter "
        "invoice events; sync confirmed healthy before Friday payroll.")
    if fix_id:
        try:
            bimo.meko.memory_promote([fix_id], bimo.agent_id,
                                         conversation_id=bimo.conversation_id)
            run.log("Day 2 · email", "Bimo", "promote",
                    "memory_promote: verified fix moved to shared knowledge "
                    "layer for every future agent")
        except Exception as exc:  # promotion needs owner/maintainer role
            run.log("Day 2 · email", "Bimo", "promote",
                    f"memory_promote not permitted here ({exc}); fix stays "
                    "in shared memory, still searchable by all agents")

    # -- Act 3, Day 3 night: Tara on voice, same symptom, new customer -
    tara = Agent(meko, run, "Tara", "voice")
    tara.open("Day 3 · night voice", "sambung-act3", "Night shift call")
    recalled3 = tara.recall(
        "Day 3 · night voice",
        "invoice sync webhook fails after API token rotation fix")
    tara.turn("Day 3 · night voice",
              "Our invoice webhooks broke after we rotated our token. "
              "Is this a known issue?",
              "Yes - we solved this exact failure this week. After a token "
              "rotation the webhook keeps signing with the old secret. I am "
              "re-registering your endpoint and replaying the failed "
              "events now; no diagnostics needed from you.",
              reasoning="Promoted fix recalled on first search; applied "
                        "without re-diagnosing. Decision trace links back "
                        "to Bimo's resolution.",
              plan=["apply RB-114 fix", "confirm sync healthy"])
    tara.learn("Day 3 · night voice",
               "RB-114 fix reused on night shift for a second customer; "
               "resolved in one call with no re-diagnosis.")
    return run


def metrics(run: Run) -> dict:
    """Baseline (no shared memory) vs Sambung, from this run's counters.

    Baseline model, stated plainly: a memory-less agent re-reads the
    full history every turn (history_chars) and re-asks every fact the
    previous agent collected (6 facts across acts 2-3). Sambung sends
    only the retrieved slice. Token estimate: chars / 4.
    """
    baseline_reasks = 6
    return {
        "searches": run.searches,
        "recall_hits": run.recall_hits,
        "memories_written": run.memories_written,
        "reasks_sambung": run.reasks,
        "reasks_baseline": baseline_reasks,
        "tokens_retrieved_slice_est": run.retrieved_chars // 4,
        "tokens_full_history_est": run.history_chars // 4,
        "token_reduction_pct": round(
            100 * (1 - run.retrieved_chars / max(run.history_chars, 1)), 1),
        "seconds": round(time.time() - run.started, 2),
    }
