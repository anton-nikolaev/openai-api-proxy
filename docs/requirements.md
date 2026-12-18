# Requirements

## Functional

- **R-F1 Route configuration.** Every model route has a non-empty source model
  ID; target model ID and JSON request overrides are optional. A route without
  overrides preserves the request body. See [model terms](model.md).
- **R-F2 Fail-closed configuration.** Unknown configuration fields, duplicate
  YAML mapping keys, malformed routes, repeated source IDs and ambiguous
  target IDs cause startup/check failure; no route is partially applied.
- **R-F3 Catalogue.** `GET /v1/models` returns only configured models present
  in the upstream catalogue, with target IDs substituted when configured.
- **R-F4 Request translation.** Configured target IDs are translated to
  source IDs. Unconfigured IDs are rejected before forwarding.
- **R-F5 Request overrides.** Configured JSON fields are recursively merged
  into inference bodies; scalar and array values replace caller values, object
  fields merge by key, and the top-level `model` cannot be overridden.
- **R-F6 Pass-through route.** If request overrides are omitted, the proxy
  preserves the caller's request body.
- **R-F7 Response translation.** The model ID in JSON and streaming completion
  responses reflects the model ID requested by the client.
- **R-F8 Configured upstream.** Request authentication and supported
  OpenAI-compatible endpoints are forwarded to the configured HTTP(S) origin.
  Configuration accepts only an origin URL; plaintext HTTP is loopback-only.
- **R-F9 Request format.** Inference endpoints accept JSON object bodies only;
  missing bodies and non-JSON content types fail before upstream forwarding.

## Non-functional

These requirements describe properties of the running product. They may apply
to the whole system or to a particular component or feature; their owner is
architecture/operations (for example, the architect or CTO), not the DoD owner.

- **R-N1 Secret handling.** No API key is configured or persisted by the
  service; request and response bodies and credentials are not logged.
- **R-N2 Safe exposure.** The default bind is loopback. Remote exposure is
  explicitly an operator responsibility and requires a private/authenticated
  network.
- **R-N3 Streaming.** Streaming responses are forwarded incrementally without
  buffering the full generation.
- **R-N4 Infrastructure privacy.** Deployment-specific values are provided
  through external runtime configuration and are not exposed in logs.