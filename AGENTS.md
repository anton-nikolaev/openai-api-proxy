# AGENTS.md — agent rules for this repository

These rules bind agents that plan, write, or review code here. The quality
checklist is [docs/dod.md](docs/dod.md), and contributor practices are defined
in [docs/development-contract.md](docs/development-contract.md). The system is
described by [docs/model.md](docs/model.md), and its decisions are recorded in
[docs/adr/](docs/adr/README.md).

## 1. Public-repository privacy

- Do not include real-world or environment-specific identifiers and values in
  tracked or generated artifacts: endpoints, network addresses, account names,
  deployment details, catalog entries, credentials, personal data, or actual
  traffic content. Use synthetic values and reserved example domains such as
  `example.invalid`.
- Use only information explicitly intended for this repository. Do not copy
  machine-local settings or unrelated private context into its files. Keep
  deployment-specific settings outside the working tree; `.gitignore` is
  hygiene, not a security boundary. Never print or log confidential values.
- Before handoff, inspect the complete tree and changes for sensitive or
  environment-specific information.
- Never create commits or push to any remote, regardless of interaction mode
  or a later request. Leave changes uncommitted for the owner to review.

## 2. Model and decisions

- Use `docs/model.md` as the shared domain vocabulary, `docs/requirements.md`
  for behavior requirements, and ADRs for recorded design decisions. Record a
  new domain/operational decision before implementing behavior that the current
  model does not cover.
- Keep behavior deterministic and consistent with the documented contract.
  Do not add persistence for confidential inputs or credentials without an
  explicit requirement.

## 3. Tests and quality

- Follow `docs/dod.md` and `docs/development-contract.md`; the latter defines
  the test workflow, required checks, and repository-wide contributor practices.
- Before handoff, review the complete change, including new files; verify
  executable behavior and accurately report checks and limitations.

## 4. Safe configuration and operation

- Configuration parsing is fail-closed: reject unknown fields, duplicate YAML
  keys, duplicate source IDs, and ambiguous exposed IDs. Do not silently
  repair or partially apply a configuration.
- Do not add implicit fallbacks or undocumented request transformations.
- Do not make operational changes or initiate billable activity unless the task
  explicitly calls for it.
- Never embed credentials in repository files; follow the documented handling
  of sensitive request metadata.