# Development and operations

## Requirements and local setup

- Python 3.11 or newer.
- PyYAML 6.x, installed from `requirements.txt`.
- Automated tests and config checks require no credentials or external network.

The development and verification rules for contributors are in the
[repository development contract](development-contract.md).

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

Create the runtime YAML outside the repository, with restrictive file
permissions. Supply `upstream_url` as an HTTPS origin and define routes with
`source_model_id`, optional `target_model_id`, and optional `request_overrides`.
Actual infrastructure values are private and must not be copied into tracked
files, command output, logs, or generated artifacts. Plain HTTP origins are
accepted only on loopback, for local fake services.

The configuration shape is:

```yaml
listen:
  host: 127.0.0.1
  port: 8000
upstream_url: https://upstream.example.invalid
models:
  - source_model_id: source/model-a
    target_model_id: client/model-a
    request_overrides:
      options:
        route: example-pool
```

The values above are synthetic and non-functional. Validate the actual private
config before starting the service:

```sh
python3 -m openai_api_proxy --config "$HOME/.config/model-proxy/config.yaml" --check-config
python3 -m openai_api_proxy --config "$HOME/.config/model-proxy/config.yaml"
curl http://127.0.0.1:8000/healthz
```

## Service unit

`systemd/openai-api-proxy.service` is a systemd user-service template. Adjust
installation paths locally; do not put host-specific paths or details in this
repository. The service uses its project virtual environment. Do not expose the
loopback listener directly to an untrusted network.

## Live validation and diagnostics

Live requests are outside automated tests and require separate authorization.
Keep probes minimal and controlled; do not log request bodies, credentials,
configured origins, or upstream response content. No recurring requests are
installed by this repository.

- `GET /healthz` reports process health only; it does not contact the upstream.
- A failed model-list request is returned as an upstream failure; the proxy
  does not fabricate a stale catalogue.
- Logs contain method, status, elapsed time, and only a generic route marker.
  They never include query strings, headers, request/response bodies, or origin
  URLs.