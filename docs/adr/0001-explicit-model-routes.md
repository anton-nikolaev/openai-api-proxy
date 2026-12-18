# ADR-0001: Explicit model routes

## Status

Accepted.

## Context

The proxy must support optional JSON request customization and an optional
alternate model ID without a separate alias or fallback subsystem. The
upstream origin, model IDs, and request customization can reveal the owner's
infrastructure; checked-in examples must not encode real deployment details.

## Decision

Represent each route as one strict YAML mapping with the required
`source_model_id` and optional `target_model_id` and `request_overrides` JSON
object. Configure the upstream origin explicitly outside the repository.
Reject unknown and duplicate fields and ambiguous IDs before starting.
Overrides are recursively merged; absent overrides leave the request body
unchanged. Forward the caller's authorization header to the configured origin.
Never put real infrastructure details in tracked files, history, logs, or
examples; use neutral synthetic values.

## Consequences

- The model catalogue can expose the target ID while requests are translated
  to the source ID.
- There is no implicit fallback or infrastructure discovery mechanism.
- Runtime configuration is kept outside the repository. It may contain
  sensitive endpoint, model, and routing values; it must not be logged.
- Synthetic test configuration uses local fake servers and reserved example
  domains only.