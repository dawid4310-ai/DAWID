"""A single-request client for the loopback llama.cpp server.

This client has no paid API, credential, URL-following, retry or tool interface.
The cloud wrapper owns fetching and pinning the separately licensed open model.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
from urllib.parse import urlsplit


MAX_RESPONSE_BYTES = 160_000


class ModelCallError(RuntimeError):
    """Preserve the bounded response when an attempted model request fails."""

    def __init__(self, message: str, *, response: dict | None = None):
        super().__init__(message)
        self.response = response


class LlamaClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", *,
                 model_id: str = "local-open-model", timeout: int = 300):
        parsed = urlsplit(base_url)
        try:
            local_ip = ipaddress.ip_address(parsed.hostname or "")
        except ValueError as exc:
            raise ValueError("A numeric loopback address is required") from exc
        if (parsed.scheme != "http" or not local_ip.is_loopback or parsed.username
                or parsed.password or parsed.path not in ("", "/")
                or parsed.query or parsed.fragment):
            raise ValueError("Only a plain HTTP numeric-loopback llama server is allowed")
        if not isinstance(timeout, int) or not 1 <= timeout <= 600:
            raise ValueError("timeout must be between 1 and 600 seconds")
        if not isinstance(model_id, str) or not model_id or len(model_id) > 300:
            raise ValueError("A bounded model identifier is required")
        self.host = parsed.hostname
        self.port = parsed.port or 80
        self.timeout = timeout
        self.model_id = model_id

    def complete(self, request: dict) -> dict:
        if request.get("model") != self.model_id:
            raise ValueError("Request model does not match the configured local model")
        body = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(body) > 100_000:
            raise ValueError("Request exceeds the bounded public packet size")
        connection = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        response_record = None
        try:
            connection.request("POST", "/v1/chat/completions", body=body,
                               headers={"Content-Type": "application/json", "Accept": "application/json"})
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            response_record = {"status_code": response.status,
                               "body": raw[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace"),
                               "truncated": len(raw) > MAX_RESPONSE_BYTES}
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ModelCallError("Model response exceeds the size limit", response=response_record)
            # No redirect is followed; no retry is performed, including for 429.
            if response.status != 200:
                raise ModelCallError(f"Local model returned HTTP {response.status}", response=response_record)
            try:
                parsed = json.loads(raw)
            except (UnicodeDecodeError, ValueError) as exc:
                raise ModelCallError("Local model returned non-JSON HTTP content", response=response_record) from exc
            if not isinstance(parsed, dict):
                raise ModelCallError("Local model returned a non-object response", response=response_record)
            return {"status_code": response.status, "body": response_record["body"], "data": parsed}
        except ModelCallError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            raise ModelCallError(f"Local model transport error: {type(exc).__name__}",
                                 response=response_record) from exc
        finally:
            connection.close()
