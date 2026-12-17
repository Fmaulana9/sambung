# Architecture

Agents (chat / email / voice, any model) -> Sambung contract layer
(search-before-solve, never-re-ask counter, learn-out-loud, promote-fix)
-> Meko MCP endpoint -> one datapack per support team:
conversations + decision traces, private->shared memory, knowledge base
(runbooks + promoted fixes), artifacts.

Local: open-source Meko server (SQLite + sqlite-vec) on 127.0.0.1:7777.
Cloud: Meko Cloud on YugabyteDB, same MCP tools, Bearer API key.
The contract layer is transport-identical in both.
