"""T-HTTP-xx: network-local proxy integration tests."""

import http.client
import io
import json
import logging
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openai_api_proxy.config import load_config_text
from openai_api_proxy.server import ProxyHandler


class FakeUpstreamHandler(BaseHTTPRequestHandler):
    calls = []
    gets = []
    sse = False
    catalogue_status = 200

    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.__class__.gets.append(self.path)
        if self.path == "/v1/models" and self.catalogue_status != 200:
            self.send_response(self.catalogue_status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/v1/models/"):
            payload = {"id": "source/model-a", "object": "model", "owned_by": "example"}
        else:
            payload = {"object": "list", "data": [
                {"id": "source/model-a", "object": "model", "owned_by": "example"},
                {"id": "source/model-b", "object": "model", "owned_by": "example"},
                {"id": "unconfigured/model", "object": "model", "owned_by": "example"},
            ]}
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.__class__.calls.append({
            "path": self.path, "body": json.loads(body),
            "authorization": self.headers.get("Authorization"),
            "api_key": self.headers.get("X-API-Key"),
            "opaque": self.headers.get("X-Client-Metadata"),
        })
        if self.__class__.sse:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            events = [
                b'data: {"id":"completion-1","object":"chat.completion.chunk","model":"source/model-a","choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"lookup","arguments":"{}"}}]}}]}\n\n',
                b"data: [DONE]\n\n",
            ]
            for event in events:
                self.wfile.write(f"{len(event):x}\r\n".encode() + event + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            return
        data = json.dumps({"id": "completion-1", "object": "chat.completion",
                           "model": "source/model-a", "choices": [{"message": {"content": "ok"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        FakeUpstreamHandler.calls = []
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstreamHandler)
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()
        cls.proxy = ThreadingHTTPServer(("127.0.0.1", 0), ProxyHandler)
        cls.proxy.daemon_threads = True
        cls.proxy.config = load_config_text(
            f"upstream_url: http://127.0.0.1:{cls.upstream.server_port}\n"
            "models:\n  - source_model_id: source/model-a\n"
            "    request_overrides:\n      options:\n        route: pool-a\n"
            "    target_model_id: client/model-a\n"
            "  - source_model_id: source/model-b\n"
        )
        threading.Thread(target=cls.proxy.serve_forever, daemon=True).start()
        cls.port = cls.proxy.server_port

    @classmethod
    def tearDownClass(cls):
        cls.proxy.shutdown()
        cls.proxy.server_close()
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def call(self, method, path, payload=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        body = json.dumps(payload).encode() if payload is not None else None
        request_headers = {"Authorization": "Bearer TEST_SECRET_KEY", "X-Client-Metadata": "kept"}
        if body is not None:
            request_headers["Content-Type"] = "application/json"
        request_headers.update(headers or {})
        conn.request(method, path, body=body, headers=request_headers)
        response = conn.getresponse()
        data = response.read()
        result = (response.status, {key.lower(): value for key, value in response.getheaders()}, data)
        conn.close()
        return result

    def test_t_http_01_catalogue_filters_and_substitutes_target_model_id(self):
        status, _, body = self.call("GET", "/v1/models")
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual([item["id"] for item in result["data"]], ["client/model-a", "source/model-b"])
        self.assertEqual(result["data"][0]["owned_by"], "example")

    def test_t_http_01b_upstream_catalogue_failure_is_not_replaced(self):
        FakeUpstreamHandler.catalogue_status = 502
        try:
            self.assertEqual(self.call("GET", "/v1/models")[0], 502)
        finally:
            FakeUpstreamHandler.catalogue_status = 200

    def test_t_http_02_target_model_translates_request_and_json_response(self):
        status, _, body = self.call("POST", "/v1/chat/completions", {
            "model": "client/model-a", "messages": [{"role": "user", "content": "private body"}],
        })
        self.assertEqual(status, 200)
        self.assertEqual(FakeUpstreamHandler.calls[-1]["body"]["model"], "source/model-a")
        self.assertEqual(json.loads(body)["model"], "client/model-a")

    def test_t_http_10_model_detail_translates_target_id_upstream_and_back(self):
        status, _, body = self.call("GET", "/v1/models/client%2Fmodel-a")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["id"], "client/model-a")
        self.assertEqual(FakeUpstreamHandler.gets[-1], "/v1/models/source/model-a")

    def test_t_http_11_streaming_chunks_are_forwarded_incrementally(self):
        FakeUpstreamHandler.sse = True
        try:
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/v1/chat/completions", json.dumps({
                "model": "client/model-a", "messages": [], "stream": True}),
                {"Content-Type": "application/json"})
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "text/event-stream")
            self.assertIn(b'"model":"client/model-a"', response.readline())
            self.assertEqual(response.readline().strip(), b"")
            conn.close()
        finally:
            FakeUpstreamHandler.sse = False

    def test_t_http_03_configured_json_overrides_merge_recursively(self):
        payload = {"model": "source/model-a", "messages": [], "tools": [{"type": "function"}],
                   "options": {"keep": "yes", "route": "caller", "fallback": ["x"]}}
        status, _, _ = self.call("POST", "/v1/chat/completions", payload)
        call = FakeUpstreamHandler.calls[-1]
        self.assertEqual(status, 200)
        self.assertEqual(call["body"]["options"], {"keep": "yes", "route": "pool-a", "fallback": ["x"]})
        self.assertEqual(call["body"]["tools"], payload["tools"])

    def test_t_http_04_route_without_overrides_is_passthrough(self):
        payload = {"model": "source/model-b", "messages": [], "options": {"route": "caller"}}
        status, _, _ = self.call("POST", "/v1/chat/completions", payload)
        self.assertEqual(status, 200)
        self.assertEqual(FakeUpstreamHandler.calls[-1]["body"], payload)

    def test_t_http_05_unknown_model_is_rejected_without_upstream(self):
        before = len(FakeUpstreamHandler.calls)
        status, _, _ = self.call("POST", "/v1/chat/completions", {"model": "not/configured", "messages": []})
        self.assertEqual(status, 404)
        self.assertEqual(len(FakeUpstreamHandler.calls), before)

    def test_t_http_12_overrides_apply_to_inference_routes(self):
        for path in ("/v1/chat/completions", "/v1/responses", "/v1/images/generations"):
            with self.subTest(path=path):
                status, _, _ = self.call("POST", path, {
                    "model": "client/model-a", "messages": [], "options": {"keep": True},
                })
                self.assertEqual(status, 200)
                call = FakeUpstreamHandler.calls[-1]
                self.assertEqual(call["body"]["options"], {"keep": True, "route": "pool-a"})
                self.assertEqual(call["body"]["model"], "source/model-a")

    def test_t_http_13_missing_model_and_override_conflicts_fail_closed(self):
        before = len(FakeUpstreamHandler.calls)
        for path, body in (("/v1/chat/completions", {"messages": []}),
                           ("/v1/responses", {"model": "client/model-a", "options": 17}),
                           ("/v1/chat/completions", {"model": "client/model-a", "options": "not-object"})):
            self.assertEqual(self.call("POST", path, body)[0], 400)
        self.assertEqual(len(FakeUpstreamHandler.calls), before)

    def test_t_http_14_malformed_catalogue_fails_closed(self):
        original = FakeUpstreamHandler.do_GET
        def malformed(handler):
            if handler.path == "/v1/models":
                data = b'{"object":"list","data":[{"invalid":true}]}'
                handler.send_response(200)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Content-Length", str(len(data)))
                handler.end_headers()
                handler.wfile.write(data)
            else:
                original(handler)
        FakeUpstreamHandler.do_GET = malformed
        try:
            status, _, body = self.call("GET", "/v1/models")
        finally:
            FakeUpstreamHandler.do_GET = original
        self.assertEqual(status, 502)
        self.assertIn(b"upstream model catalogue is invalid", body)

    def test_t_http_15_invalid_values_are_not_echoed(self):
        captured = io.StringIO()
        with redirect_stdout(captured):
            status, _, body = self.call("POST", "/v1/chat/completions", {
                "model": "client/model-a", "messages": [], "options": "PRIVATE_MARKER",
            })
        self.assertEqual(status, 400)
        self.assertNotIn(b"PRIVATE_MARKER", body)
        self.assertNotIn("PRIVATE_MARKER", captured.getvalue())

    def test_t_http_16_empty_body_does_not_bypass_required_model(self):
        before = len(FakeUpstreamHandler.calls)
        for path in ("/v1/chat/completions", "/v1/completions", "/v1/embeddings",
                     "/v1/responses", "/v1/images/generations"):
            with self.subTest(path=path):
                status, _, _ = self.call("POST", path)
                self.assertEqual(status, 400)
        self.assertEqual(len(FakeUpstreamHandler.calls), before)

    def test_t_http_18_non_json_inference_request_is_rejected(self):
        before = len(FakeUpstreamHandler.calls)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/v1/chat/completions", b"model=source%2Fmodel-b",
                     {"Content-Type": "application/x-www-form-urlencoded"})
        response = conn.getresponse()
        response.read()
        self.assertEqual(response.status, 400)
        conn.close()
        self.assertEqual(len(FakeUpstreamHandler.calls), before)

    def test_t_http_17_sensitive_values_and_request_paths_are_not_logged(self):
        captured = []
        logger = logging.getLogger("openai_api_proxy")
        class Capture(logging.Handler):
            def emit(self, record):
                captured.append(record.getMessage())
        handler = Capture()
        logger.addHandler(handler)
        try:
            self.call("POST", "/v1/chat/completions?PRIVATE_QUERY", {
                "model": "source/model-b", "messages": [{"content": "BODY_PRIVATE_MARKER"}],
            }, {"Authorization": "Bearer TEST_SECRET_MARKER"})
        finally:
            logger.removeHandler(handler)
        logs = " ".join(captured)
        for secret in ("PRIVATE_QUERY", "BODY_PRIVATE_MARKER", "TEST_SECRET_MARKER"):
            self.assertNotIn(secret, logs)

    def test_t_http_06_streaming_tool_call_and_model_translation(self):
        FakeUpstreamHandler.sse = True
        try:
            status, headers, body = self.call("POST", "/v1/chat/completions", {
                "model": "client/model-a", "messages": [], "stream": True,
            })
        finally:
            FakeUpstreamHandler.sse = False
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("content-type"), "text/event-stream")
        self.assertIn(b'"model":"client/model-a"', body)
        self.assertIn(b'"tool_calls"', body)
        self.assertIn(b"[DONE]", body)

    def test_t_http_07_forward_auth_and_opaque_headers(self):
        status, _, _ = self.call("POST", "/v1/chat/completions", {
            "model": "source/model-b", "messages": [{"content": "BODY_PRIVATE_MARKER"}],
        }, {"Authorization": "Bearer TEST_SECRET_MARKER"})
        call = FakeUpstreamHandler.calls[-1]
        self.assertEqual(status, 200)
        self.assertEqual(call["authorization"], "Bearer TEST_SECRET_MARKER")
        self.assertEqual(call["opaque"], "kept")

    def test_t_http_08_preserves_upstream_failure_without_logging_body(self):
        FakeUpstreamHandler.catalogue_status = 502
        try:
            status, _, body = self.call("GET", "/v1/models")
        finally:
            FakeUpstreamHandler.catalogue_status = 200
        self.assertEqual(status, 502)
        self.assertEqual(body, b"")

    def test_t_http_09_invalid_json_and_large_body_fail_before_upstream(self):
        before = len(FakeUpstreamHandler.calls)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/v1/chat/completions", b"{invalid", {"Content-Type": "application/json"})
        response = conn.getresponse()
        response.read()
        self.assertEqual(response.status, 400)
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest("POST", "/v1/chat/completions")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(10 * 1024 * 1024 + 1))
        conn.endheaders()
        response = conn.getresponse()
        response.read()
        self.assertEqual(response.status, 413)
        conn.close()
        self.assertEqual(len(FakeUpstreamHandler.calls), before)


if __name__ == "__main__":
    unittest.main()
