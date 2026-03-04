"""
Merge Philea and WASH Funders Group databases into a single CSV.
Deduplicates by matching on name/website, keeps data from both sources.
"""
import csv
from urllib.parse import urlparse


def normalize_domain(url):
    """Extract and normalize domain for matching."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.lower().strip())
        domain = parsed.netloc or parsed.path
        domain = domain.replace("www.", "")
        return domain
    except Exception:
        return ""


def normalize_name(name):
    """Normalize name for fuzzy matching."""
    return name.lower().strip().replace('"', '').replace("'", "").replace(",", "")


def main():
    # Read Philea
    philea = []
    with open("/Users/oisinmoriarty/Documents/irc_donors/philea_members.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            philea.append(row)

    # Read WASH
    wash = []
    with open("/Users/oisinmoriarty/Documents/irc_donors/wash_funders_members.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            wash.append(row)

    # Build merged records
    # Start with all Philea records
    merged = []
    philea_domains = {}
    philea_names = {}

    for row in philea:
        record = {
            "name": row["name"],
            "website": row["website"],
            "description": row["description"],
            "countries": row["countries"],
            "location": row["location"],
            "philea_url": row["philea_url"],
            "wash_funders_url": "",
            "source": "Philea",
            "member_type": row["member_type"],
        }
        merged.append(record)
        domain = normalize_domain(row["website"])
        if domain:
            philea_domains[domain] = len(merged) - 1
        philea_names[normalize_name(row["name"])] = len(merged) - 1

    # Add WASH records, checking for duplicates
    duplicates = []
    for row in wash:
        if row["name"] == "Anonymous members":
            continue  # Skip the anonymous placeholder

        domain = normalize_domain(row["website"])
        norm_name = normalize_name(row["name"])

        # Check for duplicate by domain or name
        match_idx = None
        if domain and domain in philea_domains:
            match_idx = philea_domains[domain]
        if match_idx is None and norm_name in philea_names:
            match_idx = philea_names[norm_name]

        if match_idx is not None:
            # Merge: add WASH info to existing Philea record
            existing = merged[match_idx]
            existing["wash_funders_url"] = "https://washfundersgroup.org/members/"
            existing["source"] = "Philea, WASH Funders"
            # Fill in description if Philea one is empty
            if not existing["description"] and row["description"]:
                existing["description"] = row["description"]
            duplicates.append((row["name"], existing["name"]))
        else:
            # New record from WASH only
            record = {
                "name": row["name"],
                "website": row["website"],
                "description": row["description"],
                "countries": "",
                "location": "",
                "philea_url": "",
                "wash_funders_url": "https://washfundersgroup.org/members/",
                "source": "WASH Funders",
                "member_type": row.get("category", ""),
            }
            merged.append(record)

    # Sort alphabetically
    merged.sort(key=lambda x: x["name"].lower())

    # Write output
    output = "/Users/oisinmoriarty/Documents/irc_donors/donors_database.csv"
    fieldnames = ["name", "website", "description", "countries", "location",
                  "philea_url", "wash_funders_url", "source", "member_type"]

    with open(output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(merged)

    print(f"Merged database saved to {output}")
    print(f"\nTotal records: {len(merged)}")
    print(f"  From Philea only: {sum(1 for r in merged if r['source'] == 'Philea')}")
    print(f"  From WASH Funders only: {sum(1 for r in merged if r['source'] == 'WASH Funders')}")
    print(f"  In both: {sum(1 for r in merged if r['source'] == 'Philea, WASH Funders')}")

    if duplicates:
        print(f"\nDuplicates merged ({len(duplicates)}):")
        for wash_name, philea_name in duplicates:
            print(f"  WASH: {wash_name} <-> Philea: {philea_name}")

    # Stats
    with_website = sum(1 for r in merged if r["website"])
    with_desc = sum(1 for r in merged if r["description"])
    with_countries = sum(1 for r in merged if r["countries"])
    print(f"\nCoverage:")
    print(f"  With website: {with_website}/{len(merged)}")
    print(f"  With description: {with_desc}/{len(merged)}")
    print(f"  With countries: {with_countries}/{len(merged)}")


if __name__ == "__main__":
    main()
