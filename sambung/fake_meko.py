"""Offline stand-in for Meko, used by tests and the no-install demo.

It implements the same surface Sambung calls, with keyword-overlap
search instead of Meko's hybrid semantic ranking. It is NOT Meko and
is labelled as a simulator wherever it is used; the real entry runs
against a local Meko server or Meko Cloud.
"""
from __future__ import annotations

import re
import uuid

_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


class FakeMeko:
    def __init__(self) -> None:
        self.memories: list[dict] = []
        self.conversations: dict[str, dict] = {}
        self.knowledge: list[dict] = []
        self.promoted: list[str] = []

    def initialize(self) -> dict:
        return {"serverInfo": {"name": "FakeMeko (simulator)", "version": "0"}}

    # -- helpers -------------------------------------------------------
    def _search(self, pool: list[dict], query: str, limit: int) -> list[dict]:
        q = _tokens(query)
        scored = []
        for item in pool:
            overlap = len(q & _tokens(item["text"]))
            if overlap:
                scored.append({**item, "score": round(overlap / max(len(q), 1), 3)})
        return sorted(scored, key=lambda h: -h["score"])[:limit]

    # -- Meko surface --------------------------------------------------
    def context_search(self, query, agent_id, limit=5, conversation_id=None):
        return {"results": {
                    "memory": self._search(self.memories, query, limit),
                    "knowledge_base": self._search(self.knowledge, query, limit),
                    "conversation": {"hits": []}},
                "match_quality": "simulated"}

    def memory_add(self, text, agent_id, conversation_id=None):
        mem = {"id": str(uuid.uuid4()), "text": text, "agent_id": agent_id}
        self.memories.append(mem)
        return {"id": mem["id"], "memory_id": mem["id"]}

    def memory_search(self, query, agent_id, limit=5):
        return {"results": self._search(self.memories, query, limit)}

    def memory_promote(self, memory_ids, agent_id, conversation_id=None):
        self.promoted.extend(memory_ids)
        for mem in self.memories:
            if mem["id"] in memory_ids:
                self.knowledge.append({"id": mem["id"], "text": mem["text"],
                                       "agent_id": agent_id})
        return {"promoted": memory_ids}

    def conversation_create(self, agent_id, session_id, title):
        cid = self.conversations.get(session_id, {}).get("id") or str(uuid.uuid4())
        self.conversations[session_id] = {"id": cid, "agent_id": agent_id,
                                          "title": title, "messages": []}
        return {"id": cid, "conversation_id": cid}

    def conversation_add_message(self, conversation_id, agent_id, user_input,
                                 output, reasoning="", plan=None):
        for conv in self.conversations.values():
            if conv["id"] == conversation_id:
                conv["messages"].append({"input": user_input, "output": output,
                                         "reasoning": reasoning, "plan": plan or []})
        return {"ok": True}

    def knowledgebase_search(self, query, agent_id, limit=5, conversation_id=None):
        return {"results": self._search(self.knowledge, query, limit)}

    def seed_knowledge(self, text: str) -> None:
        self.knowledge.append({"id": str(uuid.uuid4()), "text": text,
                               "agent_id": "runbook"})

    def datapack_metrics(self):
        return {"simulated": True, "memories": len(self.memories)}
