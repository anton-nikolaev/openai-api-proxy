"""HTTP forwarding, model translation and streaming response handling."""

import http.client
import json
import logging
import ssl
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit

LOG = logging.getLogger("openai_api_proxy")
MAX_REQUEST_BYTES = 10 * 1024 * 1024
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host",
}


def _json_response(status: int, payload: dict) -> tuple[int, dict[str, str], bytes]:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return status, {"Content-Type": "application/json", "Cache-Control": "no-store"}, data


def _replace_model_fields(payload, client_model_id: str):
    if isinstance(payload, dict):
        result = dict(payload)
        if "model" in result and isinstance(result["model"], str):
            result["model"] = client_model_id
        if "id" in result and isinstance(result["id"], str) and result.get("object") == "model":
            result["id"] = client_model_id
        return result
    return payload


class ProxyHandler(BaseHTTPRequestHandler):
    """Simple HTTP/1.1 proxy handler. The server is loopback-bound by config."""

    protocol_version = "HTTP/1.1"
    server_version = "openai-api-proxy"
    sys_version = ""

    def log_message(self, _format, *_args):
        # The base implementation includes the raw request path and query.
        pass

    def _record(self, started, status: int, route="-"):
        LOG.info("request method=%s status=%d elapsed_ms=%d route=%s",
                 self.command, status,
                 int((time.monotonic() - started) * 1000), route or "-")

    @staticmethod
    def _route_label(route) -> str:
        return "configured" if route is not None else "-"

    def _send_result(self, status: int, headers: dict[str, str], body: bytes, started, route="-"):
        self.send_response(status)
        for key, value in headers.items():
            if key.lower() not in HOP_BY_HOP and key.lower() not in {"content-length", "connection"}:
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
        self._record(started, status, route)

    def _read_request_body(self, started):
        if self.headers.get("Transfer-Encoding"):
            self._send_result(*_json_response(400, {"error": {"message": "chunked request bodies are not supported",
                                                                 "type": "invalid_request_error"}}), started)
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_result(*_json_response(400, {"error": {"message": "invalid Content-Length",
                                                                 "type": "invalid_request_error"}}), started)
            return None
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_result(*_json_response(413, {"error": {"message": "request body too large",
                                                                 "type": "invalid_request_error"}}), started)
            return None
        return self.rfile.read(length) if length else b""

    def _connection(self):
        upstream = urlsplit(self.server.config.upstream_url)
        if upstream.scheme == "https":
            return http.client.HTTPSConnection(upstream.hostname, upstream.port or 443,
                                               timeout=300, context=ssl.create_default_context()), upstream
        return http.client.HTTPConnection(upstream.hostname, upstream.port or 80, timeout=300), upstream

    def _forward(self, body: bytes | None, client_model_id: str | None, route, started):
        conn = None
        response_started = False
        try:
            conn, upstream = self._connection()
            path = self.path
            # Translate GET /v1/models/{model_id} without altering the query.
            prefix = "/v1/models/"
            path_no_query, separator, query = path.partition("?")
            detail_route = None
            if path_no_query.startswith(prefix):
                requested = unquote(path_no_query[len(prefix):])
                detail_route = self.server.config.resolve(requested)
                if detail_route is None:
                    self._send_result(*_json_response(404, {"error": {"message": "model is not configured",
                                                                         "type": "model_not_found"}}), started)
                    return
                path_no_query = prefix + quote(detail_route.source_model_id, safe="/")
                path = path_no_query + (separator + query if separator else "")

            headers = {}
            for key, value in self.headers.items():
                if key.lower() not in HOP_BY_HOP and key.lower() not in {"content-length", "accept-encoding"}:
                    headers[key] = value
            headers["Accept-Encoding"] = "identity"
            if body is not None:
                headers["Content-Length"] = str(len(body))
            if route is not None and route.request_overrides and body:
                content_type = headers.get("Content-Type", "application/json")
                if "application/json" in content_type.lower():
                    try:
                        payload = json.loads(body)
                        if not isinstance(payload, dict):
                            self._send_result(*_json_response(400, {"error": {
                                "message": "JSON request body must be an object",
                                "type": "invalid_request_error"}}), started, self._route_label(route))
                            return
                        payload = self._merge_overrides(payload, route.request_overrides)
                        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                        headers["Content-Length"] = str(len(body))
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                        self._send_result(*_json_response(400, {"error": {
                            "message": "invalid request body for configured overrides",
                            "type": "invalid_request_error"}}),
                            started, self._route_label(route))
                        return
            conn.request(self.command, path, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            response_headers = {key: value for key, value in response.getheaders()
                                if key.lower() not in HOP_BY_HOP and key.lower() != "content-length"}
            content_type = response.getheader("Content-Type", "")
            lower_type = content_type.lower()
            is_catalogue = self.command == "GET" and path_no_query == "/v1/models"
            is_stream = "text/event-stream" in lower_type
            if detail_route is not None:
                client_model_id = detail_route.target_model_id
            should_transform = status < 400 and (
                is_catalogue or (client_model_id and ("application/json" in lower_type or is_stream))
            )

            if is_stream and should_transform and self.command != "HEAD":
                response_started = True
                self.send_response(status, response.reason)
                for key, value in response_headers.items():
                    self.send_header(key, value)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                for line in response:
                    if line.startswith(b"data: ") and line.rstrip(b"\r\n") != b"data: [DONE]":
                        try:
                            event = json.loads(line[6:])
                            event = _replace_model_fields(event, client_model_id)
                            line = b"data: " + json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            pass
                    self.wfile.write(f"{len(line):x}\r\n".encode("ascii") + line + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
                self._record(started, status, self._route_label(route))
                return

            if is_catalogue and status < 400:
                data = response.read(2 * 1024 * 1024 + 1)
                if len(data) > 2 * 1024 * 1024:
                    self._send_result(*_json_response(502, {"error": {
                        "message": "upstream model catalogue is too large",
                        "type": "proxy_error"}}), started)
                    return
            else:
                data = response.read()
            if should_transform and data:
                try:
                    payload = json.loads(data)
                    if is_catalogue:
                        payload = self._filter_catalogue(payload)
                    else:
                        payload = _replace_model_fields(payload, client_model_id)
                        if detail_route is not None and isinstance(payload, dict):
                            if isinstance(payload.get("id"), str):
                                payload = dict(payload)
                                payload["id"] = detail_route.target_model_id
                    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    response_headers["Content-Type"] = "application/json"
                except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
                    # Preserve a successful but non-JSON upstream body rather
                    # than replacing it with a proxy-generated error.
                    if is_catalogue:
                        self._send_result(*_json_response(502, {"error": {
                            "message": "upstream model catalogue is invalid",
                            "type": "proxy_error"}}), started)
                        return
            response_started = True
            self._send_result(status, response_headers, data, started,
                              self._route_label(route))
        except (OSError, http.client.HTTPException, ssl.SSLError, ValueError) as exc:
            # Exception messages may contain URLs or upstream response data.
            if not isinstance(exc, (BrokenPipeError, ConnectionResetError)):
                LOG.warning("upstream_failure error_type=%s", type(exc).__name__)
            if response_started:
                self.close_connection = True
            elif not self.wfile.closed:
                self._send_result(*_json_response(502, {"error": {"message": "upstream request failed",
                                                                     "type": "proxy_error"}}), started,
                                  self._route_label(route))
        finally:
            if conn is not None:
                conn.close()

    def _filter_catalogue(self, payload):
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("upstream model catalogue has an invalid shape")
        routes_by_source = {route.source_model_id: route for route in self.server.config.routes}
        result = dict(payload)
        filtered = []
        for model in payload["data"]:
            if not isinstance(model, dict) or not isinstance(model.get("id"), str):
                raise ValueError("upstream model catalogue contains an invalid entry")
            route = routes_by_source.get(model["id"])
            if route is None:
                continue
            listed = dict(model)
            listed["id"] = route.target_model_id
            filtered.append(listed)
        result["data"] = filtered
        return result

    @staticmethod
    def _merge_overrides(payload: dict, overrides: dict) -> dict:
        """Recursively apply configured JSON fields without logging their values."""
        result = dict(payload)
        for key, value in overrides.items():
            if isinstance(value, dict):
                existing = result.get(key, {})
                if not isinstance(existing, dict):
                    raise ValueError("request field conflicts with configured overrides")
                result[key] = ProxyHandler._merge_overrides(existing, value)
            else:
                result[key] = value
        return result

    def do_GET(self):
        started = time.monotonic()
        if self.path.split("?", 1)[0] == "/healthz":
            self._send_result(*_json_response(200, {"status": "ok"}), started)
            return
        self._forward(None, None, None, started)

    def do_HEAD(self):
        self.do_GET()

    def do_OPTIONS(self):
        self._forward(None, None, None, time.monotonic())

    def do_POST(self):
        self._handle_request_body()

    def do_PUT(self):
        self._handle_request_body()

    def do_PATCH(self):
        self._handle_request_body()

    def do_DELETE(self):
        self._handle_request_body()

    def _handle_request_body(self):
        started = time.monotonic()
        body = self._read_request_body(started)
        if body is None:
            return
        route = None
        client_model_id = None
        path = self.path.split("?", 1)[0]
        inference_path = path in {
            "/v1/chat/completions", "/v1/completions", "/v1/embeddings",
            "/v1/responses", "/v1/images/generations",
        }
        if inference_path and not body:
            self._send_result(*_json_response(400, {"error": {"message": "model is required",
                                                                 "type": "invalid_request_error"}}), started)
            return
        is_json = "application/json" in self.headers.get("Content-Type", "").lower()
        if inference_path and not is_json:
            self._send_result(*_json_response(400, {"error": {
                "message": "inference request must use application/json",
                "type": "invalid_request_error"}}), started)
            return
        if body and path.startswith("/v1/") and is_json:
            try:
                payload = json.loads(body)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_result(*_json_response(400, {"error": {"message": "invalid JSON request body",
                                                                     "type": "invalid_request_error"}}), started)
                return
            if inference_path and not isinstance(payload, dict):
                self._send_result(*_json_response(400, {"error": {
                    "message": "JSON request body must be an object",
                    "type": "invalid_request_error"}}), started)
                return
            if isinstance(payload, dict) and "model" in payload:
                client_model_id = payload.get("model")
                if not isinstance(client_model_id, str):
                    self._send_result(*_json_response(400, {"error": {"message": "model must be a string",
                                                                         "type": "invalid_request_error"}}), started)
                    return
                route = self.server.config.resolve(client_model_id)
                if route is None:
                    self._send_result(*_json_response(404, {"error": {"message": "model is not configured",
                                                                         "type": "model_not_found"}}), started)
                    return
                if client_model_id != route.source_model_id:
                    payload = dict(payload)
                    payload["model"] = route.source_model_id
                    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            elif inference_path:
                self._send_result(*_json_response(400, {"error": {"message": "model is required",
                                                                     "type": "invalid_request_error"}}), started)
                return
        self._forward(body, client_model_id, route, started)


def make_server(config):
    """Create, but do not start, a loopback-only HTTP server."""
    server = ThreadingHTTPServer((config.host, config.port), ProxyHandler)
    server.daemon_threads = True
    server.config = config
    return server