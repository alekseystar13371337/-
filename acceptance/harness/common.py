# -*- coding: utf-8 -*-
"""Общие средства испытаний Спорт-Админ.РФ: разговор по HTTP и запись журнала."""
import http.client, json, os, ssl, time, uuid
from urllib.parse import urlparse, urlencode

BASE = os.environ.get("ACCEPT_BASE", "http://127.0.0.1:8013")
LOG_PATH = os.environ.get("ACCEPT_LOG", "acceptance/results/http.jsonl")


class Session:
    """Независимый HTTP-клиент с собственными cookie и CSRF-токеном."""

    def __init__(self, base=None):
        self.base = base or BASE
        u = urlparse(self.base)
        self.host, self.port = u.hostname, u.port or 80
        self.cookies = {}
        self.csrf = ""

    def _cookie_header(self):
        return "; ".join("%s=%s" % item for item in self.cookies.items())

    def _store(self, response):
        for raw in response.getheader("Set-Cookie", []) and response.headers.get_all("Set-Cookie") or []:
            part = raw.split(";", 1)[0]
            if "=" in part:
                name, value = part.split("=", 1)
                if value in ("", "deleted"):
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = value

    def request(self, method, path, body=None, form=None, raw=None, content_type=None, extra=None, timeout=30):
        started = time.perf_counter()
        headers = {"Host": "%s:%d" % (self.host, self.port), "Accept": "application/json"}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif form is not None:
            boundary = "----sportadmin" + uuid.uuid4().hex
            chunks = []
            for name, value in form:
                chunks.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, name, value)).encode("utf-8"))
            for name, filename, mime, data in (raw or []):
                chunks.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (boundary, name, filename, mime)).encode("utf-8"))
                chunks.append(data + b"\r\n")
            chunks.append(("--%s--\r\n" % boundary).encode("utf-8"))
            payload = b"".join(chunks)
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        elif content_type is not None:
            payload = raw or b""
            headers["Content-Type"] = content_type
        if self.cookies:
            headers["Cookie"] = self._cookie_header()
        if self.csrf and method not in ("GET", "HEAD"):
            headers["X-CSRFToken"] = self.csrf
        if extra:
            headers.update(extra)
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            data = response.read()
            self._store(response)
            elapsed = (time.perf_counter() - started) * 1000
            return response.status, data, elapsed, dict(response.getheaders())
        finally:
            conn.close()

    def json(self, method, path, body=None, **kw):
        status, data, elapsed, headers = self.request(method, path, body=body, **kw)
        try:
            parsed = json.loads(data.decode("utf-8")) if data else None
        except ValueError:
            parsed = None
        return status, parsed, elapsed

    def login(self, username, password):
        status, data, _ = self.json("GET", "/api/session")
        assert status == 200, status
        self.csrf = data["csrf"]
        status, data, _ = self.json("POST", "/api/login", {"username": username, "password": password})
        if status == 200:
            self.csrf = data.get("csrf", self.csrf)
        return status


def record(name, requirement, conditions, action, expected, actual, status, evidence=None):
    row = {"scenario": name, "requirement": requirement, "conditions": conditions, "action": action,
           "expected": expected, "actual": actual, "status": status, "evidence": evidence or {}}
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row