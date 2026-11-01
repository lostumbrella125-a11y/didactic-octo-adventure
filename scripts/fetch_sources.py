#!/usr/bin/env python3
"""Download every raw source used to build data/gita.json into sources/raw/.

A snapshot of these files is committed to the repo, so `scripts/build.py` works offline.
Files that already exist are reused; pass --refresh to re-download everything (the
Wikisource pages and GRETIL file may have been edited since the snapshot).
Any source that cannot be fetched is recorded in sources/raw/fetch_log.json and the
script continues with the others.

    python3 scripts/fetch_sources.py [--refresh]
"""
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gita"))
import netfetch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "sources", "raw")

WIKISOURCE_API = "https://en.wikisource.org/w/api.php"
BESANT_TITLE = "Bhagavad-Gita (Besant 4th)"

SOURCES = [
    # (key, url, dest, params)
    (
        "gretil_tei",
        "https://gretil.sub.uni-goettingen.de/gretil/corpustei/sa_bhagavadgItA-4comm.xml",
        "gretil/sa_bhagavadgItA-4comm.xml",
        None,
    ),
    (
        # OCR of the Besant 1922 scan: only used to see where the print breaks lines (validate.py)
        "besant_scan_ocr",
        "https://archive.org/download/bhagavadgitaorlo00besa/bhagavadgitaorlo00besa_djvu.txt",
        "ia/bhagavadgitaorlo00besa_djvu.txt",
        None,
    ),
    (
        "gita_gita_verse_json",
        "https://raw.githubusercontent.com/gita/gita/main/data/verse.json",
        "gita-gita/verse.json",
        None,
    ),
    (
        "gita_gita_license",
        "https://raw.githubusercontent.com/gita/gita/main/LICENSE",
        "gita-gita/LICENSE",
        None,
    ),
    (
        "besant_index",
        WIKISOURCE_API,
        "besant/index.json",
        {"action": "parse", "page": BESANT_TITLE, "prop": "wikitext", "format": "json", "formatversion": 2},
    ),
]
for ch in range(1, 19):
    SOURCES.append(
        (
            f"besant_discourse_{ch}",
            WIKISOURCE_API,
            f"besant/discourse_{ch:02d}.json",
            {
                "action": "parse",
                "page": f"{BESANT_TITLE}/Discourse {ch}",
                "prop": "text|revid",
                "format": "json",
                "formatversion": 2,
            },
        )
    )

# Preferred-but-unusable sources, probed only so the outcome is recorded in fetch_log.json.
# Telang's 1882 SBE vol. 8 translation: sacred-texts.com serves a Cloudflare bot challenge
# (HTTP 403) to scripts; we do not try to get around it. See README "Gaps and issues".
PROBES = [
    ("telang_sacred_texts", "https://sacred-texts.com/hin/sbe08/sbe0805.htm"),
]


def main():
    refresh = "--refresh" in sys.argv
    log = []
    for key, url, dest, params in SOURCES:
        path = os.path.join(RAW, dest)
        cached = os.path.exists(path) and not refresh
        print(f"{'cached ' if cached else 'fetch  '} {key}")
        try:
            body = netfetch.get(url, path, params=params, refresh=refresh)
            if dest.endswith(".json"):
                data = json.loads(body)
                if "error" in data:
                    raise RuntimeError(f"API error: {data['error']}")
            log.append({"key": key, "url": url, "params": params, "file": dest, "ok": True, "bytes": len(body)})
            if not cached and "wikisource" in url:
                time.sleep(3)  # be polite to the Wikimedia API
        except Exception as e:  # keep going; the failure is logged
            if os.path.exists(path):
                os.remove(path)
            print(f"  FAILED: {e}")
            log.append({"key": key, "url": url, "params": params, "file": dest, "ok": False, "error": str(e)})
    for key, url in PROBES:
        print(f"probe   {key}")
        try:
            netfetch.get(url, retries=1)
            log.append({"key": key, "url": url, "probe": True, "ok": True, "note": "reachable (not used by the build)"})
        except Exception as e:
            print(f"  not reachable: {e}")
            log.append({"key": key, "url": url, "probe": True, "ok": False, "error": str(e)})
    with open(os.path.join(RAW, "fetch_log.json"), "w") as f:
        json.dump(log, f, indent=2)
    # sha256 manifest of the snapshot, checked by scripts/build.py
    with open(os.path.join(RAW, "MANIFEST.sha256"), "w") as f:
        for x in log:
            if x["ok"] and not x.get("probe"):
                with open(os.path.join(RAW, x["file"]), "rb") as g:
                    f.write(f"{hashlib.sha256(g.read()).hexdigest()}  {x['file']}\n")
    bad = [x["key"] for x in log if not x["ok"] and not x.get("probe")]
    n = sum(1 for x in log if not x.get("probe"))
    print(f"done: {n - len(bad)} of {n} sources ok, {len(bad)} failed {bad if bad else ''}")


if __name__ == "__main__":
    main()
