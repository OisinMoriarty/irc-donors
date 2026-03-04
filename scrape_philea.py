"""
Scrape Philea member directory into a CSV database.
Uses the WP REST API to get the member list, then scrapes each profile page.
"""
import requests
from bs4 import BeautifulSoup
import csv
import time
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}
OUTPUT_FILE = "/Users/oisinmoriarty/Documents/irc_donors/philea_members.csv"


def get_all_members_from_api():
    """Get all members via the WP REST API (much faster than scraping the list page)."""
    members = []
    page = 1
    while True:
        url = f"https://philea.eu/wp-json/wp/v2/members?per_page=100&page={page}"
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            break
        data = resp.json()
        if not data:
            break
        for item in data:
            members.append({
                "name": BeautifulSoup(item["title"]["rendered"], "html.parser").get_text(),
                "philea_url": item["link"],
            })
        total_pages = int(resp.headers.get("X-WP-TotalPages", 1))
        if page >= total_pages:
            break
        page += 1
    return members


def scrape_member_page(member):
    """Scrape an individual member profile page for details."""
    name = member["name"]
    url = member["philea_url"]

    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"  ERROR fetching {name}: {e}")
        return {**member, "website": "", "description": "", "countries": "",
                "location": "", "member_type": ""}

    soup = BeautifulSoup(resp.text, "html.parser")

    # --- Website ---
    website = ""
    # Look for explicit website links first
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True).lower()
        if not href.startswith("http") or "philea.eu" in href:
            continue
        skip = ["facebook", "twitter", "linkedin", "youtube", "instagram",
                "cookie", "privacy", "mailto:", "t.co", "x.com"]
        if any(s in href.lower() for s in skip):
            continue
        if any(w in text for w in ["website", "visit", "www", "site", "homepage"]):
            website = href
            break
    # Fallback: first non-social external link in the main content area
    if not website:
        main = soup.find("main") or soup.find("article") or soup
        for a in main.find_all("a", href=True):
            href = a["href"]
            if not href.startswith("http") or "philea.eu" in href:
                continue
            skip = ["facebook", "twitter", "linkedin", "youtube", "instagram",
                    "cookie", "privacy", "mailto:", "t.co", "x.com", "google.com/maps"]
            if any(s in href.lower() for s in skip):
                continue
            website = href
            break

    # --- Description ---
    description = ""
    main = soup.find("main") or soup.find("article") or soup
    paragraphs = main.find_all("p")
    desc_parts = []
    for p in paragraphs:
        t = p.get_text(strip=True)
        # Skip very short, navigation, or footer-like text
        if len(t) < 40:
            continue
        if any(skip in t.lower() for skip in ["cookie", "privacy policy", "philanthropy house", "rue royale"]):
            continue
        desc_parts.append(t)
        if len(" ".join(desc_parts)) > 500:
            break
    description = " ".join(desc_parts)[:1000]

    # --- Countries / Geographic focus ---
    countries = ""
    full_text = main.get_text(" ", strip=True)
    # Common patterns on Philea member pages
    geo_patterns = [
        r"Geographic[al]?\s+(?:Focus|Scope|Reach|Area)[:\s]+([^.]+\.)",
        r"(?:Countries|Regions?)\s+of\s+(?:operation|activity|focus)[:\s]+([^.]+\.)",
        r"(?:Active|Operat(?:es?|ing)|Work(?:s|ing)?)\s+in[:\s]+([^.]+\.)",
        r"Geographic[al]?\s+(?:Focus|Scope)[^:]*:\s*(.+?)(?:\s*Programme|\s*Areas|\s*Type|\s*$)",
    ]
    for pattern in geo_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            countries = match.group(1).strip()[:300]
            break

    # --- Location ---
    location = ""
    loc_patterns = [
        r"(?:Based in|Located in|Headquartered in|Address)[:\s]+([^.]+)",
    ]
    for pattern in loc_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            location = match.group(1).strip()[:200]
            break

    # --- Member type ---
    member_type = ""
    type_keywords = [
        "Foundation and philanthropic organisation",
        "Philanthropy infrastructure organisation",
        "Associate member",
    ]
    for kw in type_keywords:
        if kw.lower() in full_text.lower():
            member_type = kw
            break

    return {
        "name": name,
        "philea_url": url,
        "website": website,
        "description": description,
        "countries": countries,
        "location": location,
        "member_type": member_type,
    }


def main():
    print("Fetching member list from API...")
    members = get_all_members_from_api()
    print(f"Found {len(members)} members\n")

    if not members:
        print("No members found!")
        sys.exit(1)

    fieldnames = ["name", "philea_url", "website", "description",
                  "countries", "location", "member_type"]
    results = []

    # Use thread pool for parallel fetching (5 concurrent requests - polite)
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(scrape_member_page, m): m for m in members}
        for i, future in enumerate(as_completed(futures), 1):
            data = future.result()
            results.append(data)
            status = "OK" if data["website"] else "no-website"
            print(f"[{i}/{len(members)}] {data['name']} ({status})")

    # Sort alphabetically by name
    results.sort(key=lambda x: x["name"].lower())

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"\nDone! Saved {len(results)} members to {OUTPUT_FILE}")

    # Print summary stats
    with_website = sum(1 for r in results if r["website"])
    with_desc = sum(1 for r in results if r["description"])
    with_countries = sum(1 for r in results if r["countries"])
    with_type = sum(1 for r in results if r["member_type"])
    print(f"  With website: {with_website}/{len(results)}")
    print(f"  With description: {with_desc}/{len(results)}")
    print(f"  With countries: {with_countries}/{len(results)}")
    print(f"  With member type: {with_type}/{len(results)}")


if __name__ == "__main__":
    main()
