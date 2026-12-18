# Repository development contract

This contract applies to contributors changing this repository and is owned by
the development team. It defines how we develop and verify changes; it is not a
set of quality attributes for the running proxy. Product behavior and
non-functional requirements belong in [requirements.md](requirements.md). The
[Definition of Done](dod.md) requires applicable parts of this contract to be
satisfied for every change and release.

## Runtime and dependencies

- Support Python 3.11 or newer.
- Use PyYAML 6.x for YAML configuration; otherwise use the Python standard
  library at runtime.
- A new third-party runtime dependency requires a documented rationale and
  updates to dependency and setup documentation.

## Tests and verification

- Use the standard-library `unittest` framework.
- Automated tests use local fake services only. They must not contact external
  systems or require real credentials.
- Record each behavior test in [test-plan.md](test-plan.md) with an inventory
  ID, and keep the inventory aligned with observable behavior.
- For behavior changes, add or update the failing test before changing the
  implementation.
- Before handoff, run both required checks:

  ```sh
  python3 -m unittest discover -s tests -v
  python3 -m openai_api_proxy --config config.example.yaml --check-config
  ```

- Report check results accurately; do not describe an unrun check as passed.

## Repository content

- Keep source code, comments, and repository documentation in English.
- Use synthetic values in tracked examples and tests. Never put credentials,
  actual deployment endpoints, infrastructure details, or private request data
  in repository artifacts or generated output. Keep deployment-specific runtime
  configuration outside the working tree; `.gitignore` is not a security
  boundary.