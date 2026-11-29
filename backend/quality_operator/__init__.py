"""Quality Operator foundation, milestone QO-1 (docs/QUALITY_OPERATOR_ARCHITECTURE.md, docs/intelligence/07).

Provider-independent metering, hard spending caps, provenance and tenant-scoped audit trail for AI calls.
Disabled by default (SIAMSIL_QUALITY_OPERATOR_ENABLED), no real provider adapter, no network access, not
mounted on any route. Money is integer micro-USD (1 USD = 1_000_000) so nothing is rounded silently."""
