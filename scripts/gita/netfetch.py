"""Tiny polite HTTP helper: honest User-Agent, on-disk cache, backoff on 429/5xx."""
import os
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "gita-db-build/0.1 (https://github.com/lostumbrella125-a11y/didactic-octo-adventure)"


def get(url, dest=None, params=None, retries=6, refresh=False):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    if dest and os.path.exists(dest) and not refresh:
        with open(dest, "rb") as f:
            return f.read()
    delay = 5
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                wait = int(e.headers.get("Retry-After") or delay)
                print(f"  HTTP {e.code} for {url[:90]}... retrying in {wait}s")
                time.sleep(wait)
                delay *= 2
                continue
            raise
        except urllib.error.URLError:
            if attempt < retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    if dest:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(body)
    return body
