# Runbook RB-114: invoice-sync webhooks fail after token rotation

After an API token rotation, invoice-sync webhooks keep signing with the
old secret and fail with 401. Fix: re-register the webhook endpoint so
it picks up the new secret, then replay the failed invoice events from
the dead-letter queue. Verified on ArusLogistik, Dec 2026.
