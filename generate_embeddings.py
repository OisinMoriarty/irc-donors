"""
Generate OpenAI embeddings for all funds in data.json.
Combines name + description + countries into a single text for each fund.
Saves vectors to embeddings.json.
"""
import json
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

DATA_FILE = "/Users/oisinmoriarty/Documents/irc_donors/data.json"
OUTPUT_FILE = "/Users/oisinmoriarty/Documents/irc_donors/embeddings.json"
MODEL = "text-embedding-3-small"


def build_text(fund):
    """Combine fund fields into a single string for embedding."""
    parts = [fund.get("name", "")]
    if fund.get("description"):
        parts.append(fund["description"])
    if fund.get("countries"):
        parts.append(f"Geographic focus: {fund['countries']}")
    if fund.get("member_type"):
        parts.append(f"Type: {fund['member_type']}")
    return " ".join(parts)


def main():
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        funds = json.load(f)

    print(f"Generating embeddings for {len(funds)} funds...")

    texts = [build_text(fund) for fund in funds]

    # Batch embed (API supports up to 2048 inputs at once)
    response = client.embeddings.create(input=texts, model=MODEL)

    embeddings = []
    for i, item in enumerate(response.data):
        embeddings.append({
            "name": funds[i]["name"],
            "index": i,
            "vector": item.embedding,
        })

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(embeddings, f)

    file_size_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"Done! Saved {len(embeddings)} embeddings to embeddings.json ({file_size_mb:.1f} MB)")
    print(f"Tokens used: {response.usage.total_tokens}")


if __name__ == "__main__":
    main()
