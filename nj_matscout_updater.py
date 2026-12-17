"""
NJ MatScout Pro — Free Weekly Auto-Updater (Python + Playwright)
Outputs: nj_matscout_data.json (Ready for app.py or 1-click "Import JSON" in nj_matscout_pro.html)

Setup (one-time):
  python3 -m pip install playwright
  python3 -m playwright install chromium

Run weekly:
  python3 nj_matscout_updater.py
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import List
from playwright.sync_api import sync_playwright

OUTPUT_FILE = Path("nj_matscout_data.json")
TARGET_WEIGHTS = {120, 126, 132}

# ---------------------------------------------------------------------------
# 1A. AUTO-DISCOVERY HUB URLS (Tournaments, Rankings, District/Team Results)
# Paste any public Trackwrestling / FloWrestling / NJ.com results page here.
# Every Sunday night, the script will discover ALL wrestlers at 120/126/132 lbs
# and automatically add new ones to nj_matscout_data.json!
# ---------------------------------------------------------------------------
EVENT_URLS_TO_CRAWL = ["https://www.flowrestling.org","https://www.trackwrestling.com/TWHome.jsp"
    # Examples (replace with the live URLs you want crawled weekly):
    # "https://www.flowrestling.org/...",
    # "https://www.trackwrestling.com/...",
]

# ---------------------------------------------------------------------------
# 1B. INDIVIDUAL WRESTLERS TO ALWAYS KEEP (Core Scouting List)
# Add any NJ wrestler you want to track. Put their public Trackwrestling or
# FloWrestling profile URL in "source_url" whenever you have it.
# ---------------------------------------------------------------------------
WRESTLERS_TO_TRACK = [
    {
        "id": "mason-cortacans",
        "name": "Mason Cortacans",
        "aliases": ["Mason Corticans"],
        "school": "Lawrence High School",
        "schoolAliases": ["Lawrence Senior", "Lawrence Senior Boys Wrestling", "Lawrence", "Lawrence HS"],
        "conference": "CVC Colonial",
        "grade": "Fr.",
        "weight": 126,
        "region": "District 22",
        "rankTier": 4,
        "sos": 66,
        "neutralIndex": 74,
        "styleTags": ["Pin Artist", "Bonus-Point Machine"],
        "notes": "Auto-updated via nj_matscout_updater.py",
        "isSample": False,
        "source_url": "",  # Paste Mason's public Trackwrestling/FloWrestling URL here
    },
    {
        "id": "allentown-dustin-wilson",
        "name": "Dustin Wilson",
        "aliases": [],
        "school": "Allentown High School",
        "schoolAliases": ["Allentown", "Allentown Boys Wrestling", "Allentown HS"],
        "conference": "CVC Colonial",
        "grade": "So.",
        "weight": 126,
        "region": "District 22",
        "rankTier": 3,
        "sos": 65,
        "neutralIndex": 70,
        "styleTags": ["CVC Opponent", "2nd Place Ronald Bond"],
        "notes": "Auto-updated via nj_matscout_updater.py",
        "isSample": False,
        "source_url": "",  # Paste Dustin's public Trackwrestling/FloWrestling URL here
    },
]


def parse_result_method(text: str):
    """Normalize match win/loss result and method into NJ MatScout Pro schema."""
    res = "L" if re.search(r"\b(loss|lost|l)\b", text, re.I) else "W"
    method = "Dec"
    if re.search(r"fall|pin", text, re.I):
        method = "Fall"
    elif re.search(r"\btf\b|tech", text, re.I):
        method = "TF"
    elif re.search(r"\bmd\b|major", text, re.I):
        method = "MD"
    elif re.search(r"\bff\b|forfeit|inj", text, re.I):
        method = "FF"

    detail_match = re.search(r"(\d+:\d+|\d+-\d+)", text)
    detail = detail_match.group(1) if detail_match else ""
    return res, method, detail


def scrape_match_rows(page, url: str, default_weight: int):
    """
    Generic Playwright table/row reader for public Trackwrestling/FloArena pages.
    Extracts visible table rows and normalizes any row that looks like a match
    (date + opponent + W/L + score).
    """
    matches = []
    if not url:
        return matches

    print(f"  -> Visiting: {url}")
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)  # Let JS tables/iframes finish rendering

    all_rows = []
    for frame in page.frames:
        try:
            rows = frame.locator("tr").all_inner_texts()
            all_rows.extend(rows)
        except Exception:
            continue

    date_pattern = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2})\b")
    for raw in all_rows:
        line = " ".join(raw.split())
        if len(line) < 10:
            continue
        d_match = date_pattern.search(line)
        if not d_match:
            continue
        if not re.search(r"\b(W|L|Fall|Pin|TF|MD|Dec|Tech|Major|FF)\b", line, re.I):
            continue

        date_str = d_match.group(1)
        res, method, detail = parse_result_method(line)
        wt_match = re.search(r"\b(106|113|120|126|132|138|144|150|157|165|175|190|215|285)\b", line)
        weight = int(wt_match.group(1)) if wt_match else default_weight

        cleaned = re.sub(date_pattern, "", line)
        cleaned = re.sub(r"\b(W|L|Fall|Pin|TF|MD|Dec|Tech|Major|FF)\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"(\d+:\d+|\d+-\d+)", "", cleaned).strip(" |,-")
        opp_name = cleaned[:40] if cleaned else "Unknown Opponent"

        matches.append({
            "date": date_str,
            "opponent": opp_name,
            "oppSchool": "",
            "result": res,
            "method": method,
            "detail": detail,
            "weight": weight,
            "oppElo": 1500,
        })

    return matches


def make_wrestler_id(name: str, school: str) -> str:
    """Create a stable ID from Name + School (never weight class, so bumps don't duplicate)."""
    slug = re.sub(r"[^a-z0-9]+", "-", f"{school}-{name}".lower()).strip("-")
    return slug or f"nj-{int(time.time())}"


def discover_wrestlers_from_events(page, urls: List[str], existing_by_id: dict):
    """
    Crawls tournament/ranking/event pages and auto-adds any newly discovered
    NJ wrestler competing at 120, 126, or 132 lbs.
    """
    discovered = 0
    for url in urls:
        if not url.strip():
            continue
        print(f"\n[Auto-Discover] Scanning event/hub page: {url}")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)
            rows = []
            for frame in page.frames:
                try:
                    rows.extend(frame.locator("tr").all_inner_texts())
                except Exception:
                    continue

            for raw in rows:
                line = " ".join(raw.split())
                wt_match = re.search(r"\b(120|126|132)\b", line)
                if not wt_match:
                    continue
                weight = int(wt_match.group(1))

                # Look for "First Last (School)" or "First Last - School" patterns
                name_match = re.search(r"([A-Z][a-z]+(?:\s+[A-Z][a-z'\-]+)+)\s*[\(\-]\s*([A-Za-z0-9\s\.\-&]+?)\)?(?:\s|$)", line)
                if not name_match:
                    continue
                name = name_match.group(1).strip()
                school = name_match.group(2).strip()
                wid = make_wrestler_id(name, school)

                if wid not in existing_by_id:
                    existing_by_id[wid] = {
                        "id": wid,
                        "name": name,
                        "aliases": [],
                        "school": school,
                        "schoolAliases": [],
                        "conference": "NJ (Auto-Discovered)",
                        "grade": "",
                        "weight": weight,
                        "region": "",
                        "rankTier": 4,
                        "sos": 65,
                        "neutralIndex": 70,
                        "styleTags": ["Auto-Discovered"],
                        "notes": f"Auto-discovered from {url}",
                        "isSample": False,
                        "matches": [],
                    }
                    discovered += 1
        except Exception as exc:
            print(f"  -> Warning: could not crawl {url} ({exc})")
        time.sleep(2.5)
    print(f"[Auto-Discover] Added {discovered} new NJ wrestler(s) across 120/126/132 lbs.")


def main():
    print("==============================================")
    print("  NJ MatScout Pro — Weekly Auto-Updater")
    print("==============================================")

    existing_by_id = {}
    if OUTPUT_FILE.exists():
        try:
            old_data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
            existing_by_id = {w["id"]: w for w in old_data if "id" in w}
        except Exception:
            pass

    output_wrestlers = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # 1. Auto-discover new wrestlers from tournament/ranking hub URLs
        if EVENT_URLS_TO_CRAWL:
            discover_wrestlers_from_events(page, EVENT_URLS_TO_CRAWL, existing_by_id)

        # 2. Update core tracked wrestlers
        tracked_ids = set()
        for entry in WRESTLERS_TO_TRACK:
            w = {k: v for k, v in entry.items() if k != "source_url"}
            tracked_ids.add(w["id"])
            url = entry.get("source_url", "").strip()
            print(f"\nChecking: {w['name']} ({w['school']})")

            if url:
                try:
                    scraped = scrape_match_rows(page, url, w["weight"])
                    w["matches"] = scraped
                    print(f"  -> Found {len(scraped)} match row(s).")
                except Exception as exc:
                    print(f"  -> Warning: could not scrape {url} ({exc}). Keeping previous matches.")
                    w["matches"] = existing_by_id.get(w["id"], {}).get("matches", [])
                time.sleep(2.5)
            else:
                print("  -> No source_url set yet (keeping existing/empty match list).")
                w["matches"] = existing_by_id.get(w["id"], {}).get("matches", [])

            output_wrestlers.append(w)

        # 3. Keep all auto-discovered wrestlers in the output JSON
        for wid, w in existing_by_id.items():
            if wid not in tracked_ids:
                output_wrestlers.append(w)

        browser.close()

    OUTPUT_FILE.write_text(json.dumps(output_wrestlers, indent=2), encoding="utf-8")
    print(f"\nDone! Saved {len(output_wrestlers)} wrestler(s) to {OUTPUT_FILE.resolve()}")
    print(f"Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == "__main__":
    main()
