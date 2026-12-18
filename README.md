# OpenAI-compatible model proxy

Clients and upstream APIs do not always agree on model IDs or request
parameters, while a general-purpose gateway can bring more account-management
and operational machinery than a single deployment needs. This service
addresses that mismatch with a small, stateless, OpenAI-compatible proxy whose
explicit per-model rules translate model IDs and merge configured JSON overrides
into inference requests. The infrastructure owner gets precise control over
these request adaptations without operating a larger gateway. The current 
contract supports model ID translation and recursive JSON overrides; it 
does not remove client-supplied fields or run arbitrary transformations.

## Model routing

Each route has a required `source_model_id` and optional fields:

- `target_model_id`: the alternate model ID presented to clients and mapped
  back to `source_model_id` when forwarding requests.
- `request_overrides`: a JSON object recursively merged into inference request
  bodies. Objects merge by key; other values replace the caller's value. The
  top-level `model` field cannot be overridden.

With only `source_model_id`, the request body is forwarded without injected
fields. The model catalogue includes only configured IDs returned by the
upstream. Unknown inference model IDs are rejected.

## Quick start

Requirements: Python 3.11+ and PyYAML 6.x.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
install -d -m 700 "$HOME/.config/model-proxy"
```

Create `$HOME/.config/model-proxy/config.yaml` outside the repository with the
upstream origin and deployment-specific routes. The origin must be an HTTPS
origin URL (or loopback HTTP for a local test service); do not include paths,
credentials, queries, or fragments. Protect the file with restrictive
permissions. Validate and run:

```sh
python -m openai_api_proxy --config "$HOME/.config/model-proxy/config.yaml" --check-config
python -m openai_api_proxy --config "$HOME/.config/model-proxy/config.yaml"
```

The default listener is `127.0.0.1:8000`. Clients supply their own
`Authorization` header; the proxy does not store credentials.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Tests use local fake HTTP servers only. See [docs/test-plan.md](docs/test-plan.md)
for the behavior inventory, [docs/requirements.md](docs/requirements.md) for
product requirements, and [docs/model.md](docs/model.md) for shared domain
terms.

## Maintainer workflow

Before publishing a change, review the complete diff and all new files, verify
the relevant checks, and inspect the result for sensitive or deployment-specific
data. Repository maintainers decide whether and when changes are committed or
sent to a remote. Contributors follow the [Definition of Done](docs/dod.md) and
[repository development contract](docs/development-contract.md).

## Security and limitations

- Keep the listener on loopback or behind an independently authenticated
  private network. This proxy does not implement client authentication.
- Never store real upstream URLs, model inventory, credentials, or routing
  values in tracked files, tests, commit messages, logs, or generated output.
- Request and response bodies are not logged. Caller authorization is forwarded
  to the configured upstream.
- A filtered model catalogue does not prove which upstream resource handled an
  inference request.
