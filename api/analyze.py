"""Vercel function behind the website's Re-Analyse button: one stock per request.

Deployed as its own Vercel project (root = this repo). The website calls it with a
shared key after checking the user is signed in; browsers never call it directly.
"""
import hmac
import json
import os
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def authorised(header) -> bool:
    key = os.environ.get("ANALYSIS_SERVICE_KEY", "")
    return bool(key) and hmac.compare_digest((header or "").encode(), f"Bearer {key}".encode())


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not authorised(self.headers.get("Authorization")):
            return self._reply(401, {"status": "error", "error": "Unauthorized"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            ticker = json.loads(self.rfile.read(min(size, 1000)))["ticker"].upper().strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            ticker = ""
        from MOSEE.constants import TICKER_PATTERN
        if not re.fullmatch(TICKER_PATTERN, ticker):
            return self._reply(400, {"status": "error", "error": "Invalid ticker symbol"})
        try:
            from scripts.run_on_demand import run_on_demand
            result = run_on_demand(ticker)
        except Exception:
            traceback.print_exc(file=sys.stderr)  # details stay in the server log
            result = {"status": "error", "ticker": ticker, "error": "Analysis failed"}
        code = 200 if result["status"] == "success" else 409 if result.get("busy") else 500
        self._reply(code, result)

    def _reply(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
