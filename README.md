# Sambung — the shift ends, the memory doesn't

**ContextCon: Remember Everything** (Yugabyte / Meko, HackerEarth) ·
Theme 02: *Never Solve It Twice*

Support customers hate repeating themselves. Yet every channel and every
shift change resets the agent: the chat agent learns the problem, the
email agent asks again, the night-shift voice agent re-diagnoses from
zero. **Sambung** (Indonesian: *to connect, to continue*) gives every
agent one shared memory — a single **Meko datapack** — and enforces a
four-step contract in code:

1. **Search before solving** — `context_search` on the shared datapack
   before asking the customer anything.
2. **Never re-ask** — facts another agent learned are recalled, not
   re-collected. The demo counts re-asks; the target is zero.
3. **Learn out loud** — durable facts go to `memory_add`; every turn is
   stored with `conversation_add_message` plus reasoning and plan, so
   the decision trace answers *"why did the agent do that?"*
4. **Promote the fix** — a verified resolution is moved with
   `memory_promote` into the shared knowledge layer, next to the
   runbooks, so any future agent inherits it on first search.

## The demo: one incident, three agents, three days

| Act | Agent | What memory does |
|---|---|---|
| Day 1 · chat | Rani | Meets Sari (ArusLogistik): invoice sync broke after a token rotation, payroll Friday, prefers WhatsApp in Bahasa Indonesia. Writes it all to memory. |
| Day 2 · email | Bimo | Recalls everything — asks nothing twice — matches runbook RB-114 in the knowledge base, fixes it, promotes the verified fix. |
| Day 3 · night voice | Tara | A second customer, same symptom. Recalls the promoted fix on first search and resolves in one call, no re-diagnosis. |

Recorded run against a real local Meko server: **0 re-asks** (baseline
without shared memory: 6), **11 recall hits**, 4 memories written,
1 promotion, ~34% fewer tokens than re-reading full history
(chars/4 estimate, method in `sambung/scenario.py:metrics`).
Replay it: https://fmaulana9.github.io/sambung/

## Run it yourself

Requires Python 3.10+, no third-party packages.

```sh
# 1. Real Meko, locally (open source, no account needed)
curl -fsSL https://mekodata.ai/install.sh | sh
meko start

# 2. Sambung against it (fresh datapack + runbook upload included)
python3 run_demo.py --fresh-datapack

# …or Meko Cloud: create a free account, Settings > API Keys, then
MEKO_API_KEY=mko_tkn_... python3 run_demo.py

# …or no install at all (labelled keyword simulator, NOT Meko)
python3 run_demo.py --offline
```

Tests (offline): `python3 -m pytest tests` or run the test functions
directly — they cover the never-re-ask contract, shared-memory
isolation between agents, and Meko's real response shapes.

## How Meko is used

One datapack per support team. Tools called over MCP
(`http://127.0.0.1:7777/mcp` locally, `https://mcp.mekodata.ai/mcp`
on Cloud): `datapack_create`, `conversation_create`,
`conversation_add_message` (with reasoning + plan = decision trace),
`context_search`, `knowledgebase_search`, `memory_add`,
`memory_promote`, runbook upload via `meko-cli upload`.
Each agent passes its own `agent_id` (`sambung:rani-chat`, …) so traces
stay attributable while memory stays shared.

Free tier note: Meko Cloud Free includes 1,000 conversation turns,
10,000 memory adds and 1,000 searches of each type (one-time
allowance); the local open-source server has no such meter, which is
why the demo defaults to it.

## Honest limits

- Agents are deterministic scripts, not LLMs — deliberately, so anyone
  can reproduce the run with no model key. Swap the reply text for a
  model call and the memory contract is unchanged.
- Customer, company and runbook are fictional scenario data.
- Token figures are chars/4 estimates from this run, not billing data.
- Built with AI assistance; scenario and code reviewed by the author.

## Layout

```
run_demo.py            entry point (real Meko / Cloud / simulator)
sambung/meko_client.py MCP client for Meko (local + Cloud)
sambung/scenario.py    the three-act scenario + metrics
sambung/fake_meko.py   labelled offline simulator for tests
data/runbook.md        RB-114, uploaded to the knowledge base
index.html, web/       recorded-run replay page
tests/                 offline tests
```

MIT licensed.
