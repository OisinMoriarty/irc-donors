"""
Scrape WASH Funders Group member directory into a CSV database.
Uses the Prismic CMS API directly.
"""
import requests
import csv
import json

OUTPUT_FILE = "/Users/oisinmoriarty/Documents/irc_donors/wash_funders_members.csv"

API_URL = "https://washfunders.cdn.prismic.io/api/v2"
TOKEN = "MC5ZOVAtUUJJQUFDQUFhd2Nt.77-977-9T--_ve-_ve-_ve-_vR9s77-9OUTvv73vv703B2jvv70Cee-_ve-_ve-_vRQ5Qu-_ve-_vRjvv70A77-9"


def main():
    # Get the API ref
    resp = requests.get(f"{API_URL}?access_token={TOKEN}", timeout=30)
    ref = resp.json()["refs"][0]["ref"]

    # Fetch the members page
    search_url = f"{API_URL}/documents/search"
    params = {
        "q": '[[at(my.page.uid, "members")]]',
        "pageSize": 1,
        "ref": ref,
        "access_token": TOKEN,
    }
    resp = requests.get(search_url, params=params, timeout=30)
    page_data = resp.json()
    body = page_data["results"][0]["data"]["body"]

    results = []
    for section in body:
        heading = section.get("primary", {}).get("heading", "")
        items = section.get("items", [])

        for item in items:
            name = item.get("organisation_name", "")
            if not name:
                continue

            about = item.get("about_text", "").strip()

            website = ""
            website_data = item.get("website_url")
            if isinstance(website_data, dict):
                website = website_data.get("url", "")

            logo_url = ""
            logo_data = item.get("logo")
            if isinstance(logo_data, dict):
                logo_url = logo_data.get("url", "")

            # Category from section heading
            category = heading if heading else "Members"

            results.append({
                "name": name,
                "category": category,
                "website": website,
                "description": about,
                "logo_url": logo_url,
                "wash_funders_page": "https://washfundersgroup.org/members/",
            })

    # Sort alphabetically
    results.sort(key=lambda x: x["name"].lower())

    fieldnames = ["name", "category", "website", "description", "logo_url", "wash_funders_page"]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"Done! Saved {len(results)} members to {OUTPUT_FILE}")
    print(f"\nBreakdown by category:")
    categories = {}
    for r in results:
        cat = r["category"]
        categories[cat] = categories.get(cat, 0) + 1
    for cat, count in categories.items():
        print(f"  {cat}: {count}")

    with_website = sum(1 for r in results if r["website"])
    with_desc = sum(1 for r in results if r["description"])
    print(f"\n  With website: {with_website}/{len(results)}")
    print(f"  With description: {with_desc}/{len(results)}")

    print("\nAll members:")
    for r in results:
        print(f"  [{r['category']}] {r['name']} - {r['website']}")


if __name__ == "__main__":
    main()
