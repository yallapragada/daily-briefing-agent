# product.md — Product steering

## What this is
A personal productivity tool for a single user. It is NOT a SaaS product, not multi-tenant,
and not user-facing. Reliability and correctness matter more than performance.

## Design philosophy
- Prefer simple, readable Python over clever abstractions
- Every failure should produce a useful error message, never a silent skip
- The report is the product — make the HTML beautiful and easy to read on mobile
- New data sources should be addable by editing config only, not by changing agent code

## Out of scope (do not implement)
- Web UI or dashboard
- Database storage of past reports
- Multi-user support
- Real-time alerts or push notifications
- Brokerage API integration (yfinance only for now)
