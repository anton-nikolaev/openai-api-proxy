# Model

The proxy connects a client that speaks the OpenAI API to an upstream API that
uses the same general request and response vocabulary. A **model** is identified
by a model ID in a request and in a model catalogue. A **model route** relates
the ID used by the upstream API to the ID by which a client addresses that same
model. A route may also be associated with **request overrides**, which describe
JSON values that adjust inference requests for that model. The **upstream
origin** is the base address of the API the proxy connects to. Runtime
configuration describes the upstream origin and model routes for a deployment;
the client supplies requests and authorization, and receives the proxy's
responses.

## Terms and relationships

- **Source model ID** — a model's ID in the upstream catalogue and the ID used
  in requests sent to the upstream API. It identifies a model route.
- **Target model ID** — the ID by which a client addresses the same model. It
  may be the same as the source model ID or a distinct ID.
- **Model route** — the relationship between a source model ID, its
  client-facing target model ID, and any request overrides associated with that
  model. Source and target IDs are two names for the same model, not separate
  destinations.
- **Request overrides** — JSON values associated with a model route that
  describe adjustments to inference requests for that model.
- **Upstream origin** — the base address of the API to which the proxy forwards
  requests. A deployment's runtime configuration associates one upstream
  origin with its model routes.

## Exchanges

The client discovers and selects a model using its client-facing ID, then sends
an inference request. The proxy uses the associated model route to connect that
client-facing model with the corresponding model at the upstream origin. The
upstream response returns to the client through the same proxy; the route keeps
the two perspectives on model identity connected across the exchange.