# -*- coding: utf-8 -*-
"""Управляемый макет API Яндекса: Метрика и Директ."""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
SCENARIO = ROOT / "mock_scenario.json"
REQUESTS = ROOT / "results" / "yandex_requests.jsonl"


def scenario():
    try:
        return json.loads(SCENARIO.read_text(encoding="utf-8"))
    except Exception:
        return {"mode": "ok"}


def metrika_payload(query):
    metrics = [item for item in query.get("metrics", [""])[0].split(",") if item]
    totals = [1234, 950, 3270, 95, 42.5, 2.1] + ([18] if len(metrics) > 6 else [])
    rows = []
    dimensions = query.get("dimensions", [""])[0]
    if dimensions:
        for index, name in enumerate(["Прямые заходы", "Переходы из поиска", "Социальные сети"][:3]):
            rows.append({"dimensions": [{"name": name}], "metrics": [400 - index * 50]})
    return {"data": rows, "totals": totals, "sampled": False}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def record(self, body):
        REQUESTS.parent.mkdir(parents=True, exist_ok=True)
        with REQUESTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"method": self.command, "path": self.path,
                                     "authorization": self.headers.get("Authorization"),
                                     "body": body.decode("utf-8", "replace")[:4000]}, ensure_ascii=False) + "\n")

    def send(self, status, payload, ctype="application/json", headers=None):
        data = payload.encode("utf-8") if isinstance(payload, str) else payload
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        conf = scenario()
        self.record(b"")
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if conf.get("mode") == "slow" and "stat" in parsed.path:
            time.sleep(10)
        if conf.get("mode") == "403":
            return self.send(403, json.dumps({"errors": [{"error_type": "access_denied"}]}))
        if conf.get("mode") == "500":
            return self.send(500, json.dumps({"errors": [{"error_type": "internal"}]}))
        if "stat/v1/data" in parsed.path:
            return self.send(200, json.dumps(metrika_payload(query) if conf.get("mode") != "empty" else {"data": [], "totals": []}))
        if "/management/v1/counter/" in parsed.path:
            return self.send(200, json.dumps({"counter": {"id": 90000001, "name": "Учебный счётчик"}}))
        if parsed.path.startswith("/direct/campaigns"):
            if conf.get("fail_direct"):
                return self.send(500, json.dumps({"error": {"error_code": 500}}))
            return self.send(200, json.dumps({"result": {"Campaigns": [
                {"Id": "101", "Name": "Осенняя кампания", "DailyBudget": {"Amount": 500000000}}]}}))
        return self.send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        conf = scenario()
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        self.record(raw)
        if conf.get("mode") == "slow":
            time.sleep(10)
        if self.path.startswith("/direct/campaigns"):
            if conf.get("fail_direct"):
                return self.send(500, json.dumps({"error": {"error_code": 500}}))
            return self.send(200, json.dumps({"result": {"Campaigns": [
                {"Id": "101", "Name": "Осенняя кампания", "DailyBudget": {"Amount": 500000000}}]}}))
        if conf.get("mode") == "403":
            return self.send(403, json.dumps({"error": {"error_code": 53}}))
        if conf.get("mode") == "preparing":
            return self.send(201, "", "text/plain", {"retryIn": "30"})
        if conf.get("fail_direct"):
            return self.send(500, json.dumps({"error": {"error_code": 500}}))
        header = "CampaignId\tCampaignName\tDate\tImpressions\tClicks\tCost\tConversions_42_AUTO\n"
        row = "101\tОсенняя кампания\t2026-11-20\t1200\t34\t1500.50\t12\n"
        return self.send(200, header + row, "text/tab-separated-values")


def serve(port=8021):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    serve()
    print("mock started")
    while True:
        time.sleep(1)