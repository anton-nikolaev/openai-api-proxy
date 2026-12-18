# Test plan

The test inventory describes observable behavior. Unit and integration tests
use `unittest`, loopback fake servers, and no live credentials or network.

## Run

```sh
python3 -m unittest discover -s tests -v
python3 -m openai_api_proxy --config config.example.yaml --check-config
```

## Inventory

### Configuration (`tests/test_config.py`)

- **T-CFG-01** — source-only route loads and resolves to itself with no overrides.
- **T-CFG-02** — optional request overrides and target ID load and resolve to source.
- **T-CFG-03** — upstream origin is required and rejects credentials, paths,
  remote plaintext HTTP, and other invalid origin URL components.
- **T-CFG-04** — unknown fields, duplicate YAML keys, and duplicate source IDs
  are rejected.
- **T-CFG-05** — duplicate target IDs and source/target collisions are rejected.
- **T-CFG-06** — malformed YAML, invalid origin URLs, empty IDs, wrong types,
  invalid JSON override values, and empty model lists are rejected before startup.

### HTTP forwarding (`tests/test_proxy.py`)

- **T-HTTP-01** — configured target ID is listed only when its source ID
  exists upstream; catalog data is preserved and the ID is replaced.
- **T-HTTP-02** — inference accepts source and target IDs, forwards the source
  ID, and returns the caller's ID in the JSON response.
- **T-HTTP-03** — configured JSON overrides merge recursively while preserving
  caller fields that are not overridden.
- **T-HTTP-04** — source-only route leaves its request model and body unchanged.
- **T-HTTP-05** — unconfigured model is rejected without an upstream request.
- **T-HTTP-06** — a streaming tool-call response stays incremental and valid;
  model ID translation does not alter tool-call deltas.
- **T-HTTP-07** — caller authorization and opaque headers are forwarded; credentials
  and bodies do not appear in logs.
- **T-HTTP-08** — upstream status/error bodies and non-stream responses are
  forwarded correctly without logging their contents.
- **T-HTTP-09** — malformed request JSON and oversized request bodies fail
  closed before upstream forwarding.
- **T-HTTP-10** — configured target ID is accepted by `GET /v1/models/{id}`,
  translated to its source ID upstream, and translated back in the JSON result.
- **T-HTTP-11** — a streaming event arrives while the upstream is still open;
  body translation does not buffer the full stream.
- **T-HTTP-12** — configured overrides and ID translation also apply to
  Responses and image JSON inference endpoints.
- **T-HTTP-13** — missing inference model and malformed override conflicts fail
  closed before contacting upstream.
- **T-HTTP-14** — malformed upstream model catalogue fails closed rather than
  silently exposing an empty/partial model list.
- **T-HTTP-15** — client-controlled invalid extension values are not echoed in
  validation errors or output.
- **T-HTTP-16** — an empty body on an inference endpoint is rejected because
  the required model cannot be supplied.
- **T-HTTP-17** — configured origin details, request bodies, headers, and
  override values are not included in logs or errors.
- **T-HTTP-18** — inference endpoints reject non-JSON content types before
  forwarding.