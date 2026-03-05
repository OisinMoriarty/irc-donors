"""
Vercel serverless function: POST /api/match
Accepts a mission statement and returns the top matching funds
using cosine similarity against pre-computed embeddings.
"""
import json
import os
import math
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler

# Load data at cold start
DATA_DIR = os.path.join(os.path.dirname(__file__), "..")
with open(os.path.join(DATA_DIR, "embeddings.json"), "r") as f:
    EMBEDDINGS = json.load(f)
with open(os.path.join(DATA_DIR, "data.json"), "r") as f:
    FUNDS = json.load(f)

MODEL = "text-embedding-3-small"


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def get_embedding(text, api_key):
    """Call OpenAI embeddings API using urllib (no external dependencies)."""
    url = "https://api.openai.com/v1/embeddings"
    payload = json.dumps({"input": text, "model": MODEL}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["data"][0]["embedding"]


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

        try:
            query_vector = get_embedding(mission, api_key)
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="replace")
            self._respond(500, {"error": f"OpenAI API error: {e.code} {error_body[:200]}"})
            return
        except Exception as e:
            self._respond(500, {"error": f"Embedding failed: {str(e)}"})
            return

        # Compute similarities
        scores = []
        for emb in EMBEDDINGS:
            idx = emb["index"]
            sim = cosine_similarity(query_vector, emb["vector"])
            scores.append((idx, sim))

        scores.sort(key=lambda x: x[1], reverse=True)
        top = scores[:10]

        results = []
        for idx, sim in top:
            fund = FUNDS[idx]
            results.append({
                "name": fund["name"],
                "website": fund.get("website", ""),
                "description": fund.get("description", ""),
                "countries": fund.get("countries", ""),
                "philea_url": fund.get("philea_url", ""),
                "wash_funders_url": fund.get("wash_funders_url", ""),
                "source": fund.get("source", ""),
                "score": round(sim * 100, 1),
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
