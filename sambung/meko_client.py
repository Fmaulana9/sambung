"""Minimal MCP client for Meko (local open-source server or Meko Cloud).

Meko speaks MCP over streamable HTTP. Locally it listens on
http://127.0.0.1:7777/mcp with no auth; Meko Cloud is
https://mcp.mekodata.ai/mcp with a Bearer API key (``mko_tkn_...``)
created in Settings > API Keys. The key is read from the MEKO_API_KEY
environment variable and never logged.

Only the tools Sambung needs are wrapped, but ``call`` can reach any
of Meko's tools.
"""
from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field

LOCAL_URL = "http://127.0.0.1:7777/mcp"
CLOUD_URL = "https://mcp.mekodata.ai/mcp"


class MekoError(RuntimeError):
    pass


@dataclass
class MekoClient:
    url: str = LOCAL_URL
    api_key: str | None = None
    datapack_id: str | None = None
    _id: int = field(default=0, repr=False)

    @classmethod
    def from_env(cls) -> "MekoClient":
        key = os.environ.get("MEKO_API_KEY") or None
        url = os.environ.get("MEKO_MCP_URL") or (CLOUD_URL if key else LOCAL_URL)
        return cls(url=url, api_key=key,
                   datapack_id=os.environ.get("MEKO_DATAPACK_ID") or None)

    # -- transport -----------------------------------------------------
    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id,
                           "method": method, "params": params}).encode()
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream",
                   "User-Agent": "sambung/0.1"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode()
        except OSError as exc:  # connection refused, DNS, HTTP error
            raise MekoError(f"Meko unreachable at {self.url}: {exc}") from exc
        # Streamable HTTP may answer as SSE frames; take the last data: line.
        if raw.startswith("event:") or "\ndata:" in raw:
            lines = [ln[5:].strip() for ln in raw.splitlines()
                     if ln.startswith("data:")]
            raw = lines[-1] if lines else raw
        msg = json.loads(raw)
        if "error" in msg:
            raise MekoError(f"Meko error on {method}: {msg['error']}")
        return msg.get("result", {})

    def initialize(self) -> dict:
        return self._rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "sambung", "version": "0.1"}})

    def call(self, tool: str, arguments: dict | None = None) -> dict:
        args = dict(arguments or {})
        if self.datapack_id and "datapack_id" not in args:
            args["datapack_id"] = self.datapack_id
        result = self._rpc("tools/call", {"name": tool, "arguments": args})
        if result.get("isError"):
            raise MekoError(f"{tool} failed: {result}")
        parsed = self._unwrap(result)
        if isinstance(parsed, dict) and parsed.get("error"):
            raise MekoError(f"{tool}: {parsed['error']} - {parsed.get('detail','')}")
        return parsed
    @staticmethod
    def _unwrap(result: dict) -> dict:
        # Prefer structured content; fall back to parsing text blocks.
        # Local Meko wraps the payload as {"result": "<json string>"}.
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            inner = structured.get("result")
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    return parsed if isinstance(parsed, dict) else {"value": parsed}
                except ValueError:
                    return {"text": inner}
            return structured
        texts = [c.get("text", "") for c in result.get("content", [])
                 if c.get("type") == "text"]
        joined = "\n".join(texts).strip()
        try:
            parsed = json.loads(joined)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except (ValueError, TypeError):
            return {"text": joined}

    # -- the tools Sambung uses ---------------------------------------
    def context_search(self, query: str, agent_id: str, limit: int = 5,
                       conversation_id: str | None = None) -> dict:
        args = {"query": query, "agent_id": agent_id, "limit": limit}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return self.call("context_search", args)

    def memory_add(self, text: str, agent_id: str,
                   conversation_id: str | None = None) -> dict:
        args = {"text": text, "agent_id": agent_id}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return self.call("memory_add", args)

    def memory_search(self, query: str, agent_id: str, limit: int = 5) -> dict:
        return self.call("memory_search",
                         {"query": query, "agent_id": agent_id, "limit": limit})

    def memory_promote(self, memory_ids: list[str], agent_id: str,
                       conversation_id: str | None = None) -> dict:
        args = {"memory_ids": memory_ids, "agent_id": agent_id}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return self.call("memory_promote", args)

    def datapack_create(self, name: str,
                        conversation_id: str | None = None) -> dict:
        args = {"name": name}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return self.call("datapack_create", args)

    def knowledgebase_upload_file(self, path: str, agent_id: str,
                                  conversation_id: str) -> dict:
        return self.call("knowledgebase_upload_file",
                         {"path": path, "agent_id": agent_id,
                          "conversation_id": conversation_id})

    def conversation_create(self, agent_id: str, session_id: str,
                            title: str) -> dict:
        return self.call("conversation_create",
                         {"agent_id": agent_id, "session_id": session_id,
                          "title": title})

    def conversation_add_message(self, conversation_id: str, agent_id: str,
                                 user_input: str, output: str,
                                 reasoning: str = "",
                                 plan: list[str] | None = None) -> dict:
        args = {"conversation_id": conversation_id, "agent_id": agent_id,
                "input": user_input, "output": output}
        if reasoning:
            args["reasoning"] = reasoning
        if plan:
            args["plan"] = plan
        return self.call("conversation_add_message", args)

    def knowledgebase_search(self, query: str, agent_id: str,
                             limit: int = 5,
                             conversation_id: str | None = None) -> dict:
        args = {"query": query, "agent_id": agent_id, "limit": limit}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return self.call("knowledgebase_search", args)

    def datapack_metrics(self) -> dict:
        return self.call("datapack_metrics", {})


def flatten_search(result: dict) -> list[dict]:
    """Normalise context_search / memory_search output to a hit list.

    Real Meko context_search: {"results": {"memory": [...],
    "knowledge_base": [...], "conversation": {"hits": [...]}},
    "token_savings": {...}}. memory/knowledgebase search: {"results": [...]}.
    """
    hits: list[dict] = []
    results = result.get("results")
    if isinstance(results, dict):
        for bucket in ("memory", "knowledge_base", "conversation"):
            section = results.get(bucket)
            if isinstance(section, dict):
                section = section.get("hits") or section.get("results") or []
            for item in section or []:
                if isinstance(item, dict):
                    hits.append({"bucket": bucket, **item})
    elif isinstance(results, list):
        hits.extend({"bucket": "memory", **i} for i in results
                    if isinstance(i, dict))
    return hits


def hit_text(hit: dict) -> str:
    for key in ("text", "chunk_text", "memory", "content", "snippet", "title"):
        if hit.get(key):
            return str(hit[key])
    return json.dumps(hit)[:300]
