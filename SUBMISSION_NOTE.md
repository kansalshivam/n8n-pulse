# Submission note for Dharma Angels

Thank you for the opportunity to build this exercise.

I approached n8n Pulse as a small but real operational product rather than a
one-off scraper: multiple independent evidence sources, transparent country
provenance, materialized scores, automated refresh, health checks, and a
reviewer-facing dashboard. The design goal was to make popularity signals
useful without overstating what the underlying platforms can prove.

That emphasis on trustworthy data and durable automation is inspired by the
idea of aligning product outcomes with the people who rely on them. The system
is deliberately easy to inspect, operate, and extend for a portfolio team
building data-driven products across the United States and India.

## Reviewer path

1. Open the deployed dashboard at `/` for a quick coverage and quality view.
2. Open `/docs` for the complete REST API contract.
3. Check `/insights/quality` and `/status` for data provenance and collector
   evidence.
4. Trigger `POST /refresh`, then confirm that live records return
   `X-Data-Source: LIVE`.

The committed fallback dataset is used only when the live database has no
records. It is labelled `X-Data-Source: CACHED_FALLBACK` in every API response
so it cannot be mistaken for a successful live collection.
