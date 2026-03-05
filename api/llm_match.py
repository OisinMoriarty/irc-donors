"""
Vercel serverless function: POST /api/llm_match
Sends all 309 fund descriptions to GPT-4o-mini and asks it to
pick and rank the top 10 matches for a given mission statement.
"""
import json
import os
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler

# Load fund data at cold start
DATA_DIR = os.path.join(os.path.dirname(__file__), "..")
with open(os.path.join(DATA_DIR, "data.json"), "r") as f:
    FUNDS = json.load(f)

# Pre-build the compact fund catalogue (sent with every request)
FUND_LINES = []
for i, fund in enumerate(FUNDS):
    parts = [fund["name"]]
    if fund.get("description"):
        parts.append(fund["description"][:200])
    if fund.get("countries"):
        parts.append(f"Geography: {fund['countries'][:100]}")
    FUND_LINES.append(f"{i}. " + " | ".join(parts))
FUND_CATALOGUE = "\n".join(FUND_LINES)

SYSTEM_PROMPT = """You are a philanthropic funding expert. You will be given a catalogue of funds and a charity's mission statement. Your job is to identify the 10 funds from the catalogue that are the best match for the charity.

Consider:
- Thematic alignment (do they fund similar causes?)
- Geographic overlap (do they work in the same regions?)
- Scale and approach compatibility

Return ONLY valid JSON — no markdown, no explanation outside the JSON. Use this exact format:
[
  {"index": 0, "score": 85, "reason": "One sentence explaining why this fund matches."},
  ...
]

Return exactly 10 results, sorted by score descending. Scores should be 1-100."""


def call_openai_chat(messages, api_key):
    """Call OpenAI Chat Completions API using urllib."""
    url = "https://api.openai.com/v1/chat/completions"
    payload = json.dumps({
        "model": "gpt-4o-mini",
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2000,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self._respond(400, {"error": "Invalid JSON"})
            return

        mission = data.get("mission", "").strip()
        if not mission:
            self._respond(400, {"error": "Missing 'mission' field"})
            return

        if len(mission) > 5000:
            self._respond(400, {"error": "Mission statement too long (max 5000 chars)"})
            return

        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            self._respond(500, {"error": "OpenAI API key not configured"})
            return

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"## Fund Catalogue\n{FUND_CATALOGUE}\n\n## Charity Mission Statement\n{mission}"},
        ]

        try:
            raw_response = call_openai_chat(messages, api_key)
            # Strip markdown code fences if present
            cleaned = raw_response.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
                cleaned = cleaned.rsplit("```", 1)[0]
            matches = json.loads(cleaned)
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="replace")
            self._respond(500, {"error": f"OpenAI API error: {e.code} {error_body[:200]}"})
            return
        except json.JSONDecodeError:
            self._respond(500, {"error": f"Failed to parse LLM response as JSON: {raw_response[:300]}"})
            return
        except Exception as e:
            self._respond(500, {"error": f"LLM search failed: {str(e)}"})
            return

        # Enrich with full fund data
        results = []
        for match in matches[:10]:
            idx = match.get("index", 0)
            if idx < 0 or idx >= len(FUNDS):
                continue
            fund = FUNDS[idx]
            results.append({
                "name": fund["name"],
                "website": fund.get("website", ""),
                "description": fund.get("description", ""),
                "countries": fund.get("countries", ""),
                "philea_url": fund.get("philea_url", ""),
                "wash_funders_url": fund.get("wash_funders_url", ""),
                "source": fund.get("source", ""),
                "score": match.get("score", 0),
                "reason": match.get("reason", ""),
            })

        self._respond(200, {"results": results})

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _respond(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
