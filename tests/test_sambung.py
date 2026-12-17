"""Offline tests: scenario contract + Meko response-shape handling."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sambung.fake_meko import FakeMeko
from sambung.meko_client import MekoClient, flatten_search, hit_text
from sambung.scenario import metrics, run_scenario


def test_scenario_never_reasks():
    run = run_scenario(FakeMeko())
    m = metrics(run)
    assert m["reasks_sambung"] == 0
    assert m["recall_hits"] >= 5
    assert m["memories_written"] == 4
    kinds = [e.kind for e in run.events]
    assert "promote" in kinds and kinds.count("search") >= 3


def test_agents_share_one_memory():
    meko = FakeMeko()
    run_scenario(meko)
    # Bimo and Tara wrote into the same store Rani started.
    agents = {mem["agent_id"] for mem in meko.memories}
    assert agents == {"sambung:rani-chat", "sambung:bimo-email",
                      "sambung:tara-voice"}
    assert meko.promoted, "verified fix must be promoted to shared layer"


def test_flatten_real_meko_context_search_shape():
    payload = {"results": {
        "memory": [{"id": "1", "memory": "fact", "score": 0.9}],
        "knowledge_base": [{"id": "2", "chunk_text": "runbook"}],
        "conversation": {"hits": [{"id": "3", "text": "old chat"}]}},
        "token_savings": {"tokens_saved": 800}}
    hits = flatten_search(payload)
    assert [h["bucket"] for h in hits] == ["memory", "knowledge_base",
                                           "conversation"]
    assert hit_text(hits[0]) == "fact"
    assert hit_text(hits[1]) == "runbook"


def test_unwrap_local_meko_result_string():
    raw = {"structuredContent": {"result": '{"id": "abc"}'},
           "content": [{"type": "text", "text": '{"id": "abc"}'}]}
    assert MekoClient._unwrap(raw) == {"id": "abc"}


def test_client_defaults_to_local_without_key(monkeypatch=None):
    import os
    os.environ.pop("MEKO_API_KEY", None)
    os.environ.pop("MEKO_MCP_URL", None)
    assert MekoClient.from_env().url == "http://127.0.0.1:7777/mcp"
