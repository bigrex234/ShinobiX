#!/usr/bin/env python3
"""
SHINOBI INDEX portrait repair tool.

Run from the project root:
    python3 scripts/fetch_portraits.py

It resumes from the current CSV: valid local image_url entries are kept.
It retries temporary API failures, slows requests to reduce rate limits,
uses known aliases for awkward character names, and never accepts weak matches.
"""
import csv
import re
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "characters.csv"
IMAGE_DIR = ROOT / "static" / "images" / "characters"
API_URL = "https://graphql.anilist.co"

QUERY = """
query ($search: String) {
  Character(search: $search) {
    id
    name { full }
    image { large }
  }
}
"""

# Query aliases for names in the SHINOBI INDEX CSV that may be formatted
# differently from AniList's character catalogue.
ALIASES = {
    "ObitoUchiha": ["Obito Uchiha", "Obito"],
    "Nagato / Pain": ["Nagato", "Pain"],
    "Zetsu(Black and White)": ["Zetsu"],
    "IndraOtsutsuki": ["Indra Otsutsuki", "Indra"],
    "AsuraOtsutsuki": ["Asura Otsutsuki", "Asura"],
    "DanzoShimura": ["Danzo Shimura", "Danzō Shimura"],
    "ChojiAkimichi": ["Choji Akimichi", "Chōji Akimichi"],
    "Might Guy": ["Guy", "Might Guy"],
    "Fourth Raikage A": ["A (Fourth Raikage)", "Fourth Raikage"],
    "Onoki": ["Ōnoki", "Onoki"],
    "Mu": ["Mū", "Second Tsuchikage"],
    "Kurotsuchi": ["Kurotsuchi"],
    "Neji Hyuga": ["Neji Hyūga", "Neji Hyuga"],
    "Hinata Hyuga": ["Hinata Hyūga", "Hinata Hyuga"],
    "Kurenai Yuhi": ["Kurenai Yūhi", "Kurenai Yuhi"],
    "Kaguya Otsutsuki": ["Kaguya Ōtsutsuki", "Kaguya Otsutsuki"],
    "Hagoromo Otsutsuki": ["Hagoromo Ōtsutsuki", "Hagoromo Otsutsuki"],
    "Hamura Otsutsuki": ["Hamura Ōtsutsuki", "Hamura Otsutsuki"],
    "Momoshiki Otsutsuki": ["Momoshiki Ōtsutsuki", "Momoshiki Otsutsuki"],
    "Kinshiki Otsutsuki": ["Kinshiki Ōtsutsuki", "Kinshiki Otsutsuki"],
    "Isshiki Otsutsuki": ["Isshiki Ōtsutsuki", "Isshiki Otsutsuki"],
    "Urashiki Otsutsuki": ["Urashiki Ōtsutsuki", "Urashiki Otsutsuki"],
    "Shibai Otsutsuki": ["Shibai Ōtsutsuki", "Shibai Otsutsuki"],
}

def norm(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())

def local_image_exists(value):
    if not value:
        return False
    # CSV stores paths like /static/images/characters/name.png
    rel = value.lstrip("/")
    return (ROOT / rel).is_file()

def request_character(session, search_name, max_attempts=3):
    payload = {"query": QUERY, "variables": {"search": search_name}}
    for attempt in range(max_attempts):
        try:
            response = session.post(
                API_URL,
                json=payload,
                timeout=(15, 25),
            )

            # A 404 from the GraphQL endpoint is not a character-not-found
            # response. It means the API endpoint/gateway itself is unavailable.
            # Stop immediately instead of sleeping and repeating 5 times.
            if response.status_code == 404:
                raise SystemExit(
                    "\\nAniList returned HTTP 404 for its GraphQL endpoint. "
                    "This is an API/network availability problem, not a missing "
                    "character. Stop here; your existing local portraits are safe. "
                    "Use the manual local-image method or try again later."
                )

            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    wait = max(2, min(float(retry_after), 60)) if retry_after else min(10 * (attempt + 1), 30)
                except ValueError:
                    wait = min(10 * (attempt + 1), 30)
                if attempt == max_attempts - 1:
                    response.raise_for_status()
                print(f"      AniList busy ({response.status_code}); retrying in {wait:.0f}s...")
                time.sleep(wait)
                continue

            response.raise_for_status()
            body = response.json()
            if body.get("errors"):
                raise RuntimeError(body["errors"][0].get("message", "AniList GraphQL error"))
            return (body.get("data") or {}).get("Character")

        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt == max_attempts - 1:
                raise exc
            wait = min(5 * (attempt + 1), 15)
            print(f"      Connection issue; retrying in {wait}s...")
            time.sleep(wait)

    return None

def choose_image_result(csv_name, result, allow_alias=False):
    if not result:
        return None
    matched_name = ((result.get("name") or {}).get("full") or "").strip()
    image_url = (result.get("image") or {}).get("large")
    score = SequenceMatcher(None, norm(csv_name), norm(matched_name)).ratio()
    # Alias queries are reviewed with a slightly lower threshold, but still
    # reject obviously unrelated results.
    threshold = 0.78 if allow_alias else 0.90
    if not image_url or score < threshold:
        return None
    return matched_name, image_url, score

def main():
    if not CSV_PATH.exists():
        raise SystemExit(f"CSV not found: {CSV_PATH}")
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = list(reader)

    if "character_name" not in fields:
        raise SystemExit("CSV is missing the character_name column.")
    if "image_url" not in fields:
        fields.append("image_url")
        for row in rows:
            row["image_url"] = ""

    session = requests.Session()
    session.headers.update({
        "User-Agent": "SHINOBI-INDEX portrait importer (local development)",
        "Accept": "application/json",
    })

    downloaded = kept = skipped = failed = 0
    force = "--force" in sys.argv

    print(f"Repairing portraits for {len(rows)} CSV entries.")
    print("Existing local portraits will be preserved. This can take several minutes.\n")

    for index, row in enumerate(rows, 1):
        name = (row.get("character_name") or "").strip()
        current = (row.get("image_url") or "").strip()
        if not name:
            skipped += 1
            continue

        if current and local_image_exists(current) and not force:
            kept += 1
            print(f"[{index}/{len(rows)}] KEEP  {name}")
            continue

        search_terms = [name] + ALIASES.get(name, [])
        match = None
        try:
            for term_index, term in enumerate(search_terms):
                try:
                    result = request_character(session, term)
                except Exception as exc:
                    print(f"      Search '{term}' failed: {exc}")
                    continue

                match = choose_image_result(name, result, allow_alias=(term_index > 0))
                if match:
                    break
                # Wait between searches to avoid triggering AniList rate limits.
                time.sleep(3.0)

            if not match:
                print(f"[{index}/{len(rows)}] NEEDS IMAGE  {name}")
                skipped += 1
                time.sleep(3.0)
                continue

            matched_name, source_url, score = match
            image_response = session.get(source_url, timeout=(20, 40))
            image_response.raise_for_status()
            content_type = image_response.headers.get("Content-Type", "").lower()
            if not content_type.startswith("image/"):
                raise ValueError(f"Expected an image, got {content_type or 'unknown content type'}")

            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            suffix = Path(urlparse(source_url).path).suffix.lower()
            if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
                suffix = ".jpg"
            filename = slug + suffix
            (IMAGE_DIR / filename).write_bytes(image_response.content)
            row["image_url"] = f"/static/images/characters/{filename}"
            downloaded += 1
            print(f"[{index}/{len(rows)}] DOWNLOADED {name} (matched: {matched_name}; {score:.2f})")
        except Exception as exc:
            failed += 1
            print(f"[{index}/{len(rows)}] FAILED {name}: {exc}")

        # Global pacing, including successful requests.
        time.sleep(3.0)

    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print("\nPortrait repair finished.")
    print(f"New downloads: {downloaded}")
    print(f"Existing local portraits kept: {kept}")
    print(f"Still need a manual image: {skipped}")
    print(f"Errors after retries: {failed}")
    print("Restart Flask and refresh the browser.")
    print("Only use images you have permission to display; review AniList terms before public/commercial use.")

if __name__ == "__main__":
    main()
