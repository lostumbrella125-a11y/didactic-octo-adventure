"""POST to an SSE endpoint and report when each event arrived (to prove nothing buffers it).

  python3 sse_check.py URL [--cacert FILE] [--host HOST] [--token JWT] [--body JSON] [--expect stub|real]

Prints one JSON object: status, content_type, events [{event, t}], first_event_s, total_s.
With --expect it then checks the stream (exit 1 with a FAIL line if it looks buffered or wrong).
Standard library only; connects directly (no proxy).
"""

import argparse
import http.client
import json
import os
import ssl
import sys
import time
import urllib.parse

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("--cacert")
ap.add_argument("--host", help="Host header (e.g. 10.0.2.2 for the emulator case)")
ap.add_argument("--token")
ap.add_argument("--body", default='{"question": "How do I deal with anger?", "conversation_id": null}')
ap.add_argument("--timeout", type=float, default=200)
ap.add_argument("--expect", choices=["stub", "real"], help="also assert the stream was not buffered")
a = ap.parse_args()

u = urllib.parse.urlsplit(a.url)
if u.scheme == "https":
    ctx = ssl.create_default_context(cafile=a.cacert)
    conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=a.timeout, context=ctx)
else:
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=a.timeout)
headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
if a.host:
    headers["Host"] = a.host
if a.token:
    headers["Authorization"] = f"Bearer {a.token}"

t0 = time.monotonic()
conn.request("POST", u.path or "/", body=a.body.encode(), headers=headers)
resp = conn.getresponse()
out = {"status": resp.status, "content_type": resp.getheader("Content-Type"), "events": []}
if resp.status != 200:
    out["body"] = resp.read().decode(errors="replace")[:500]
    print(json.dumps(out))
    # Real app without ANTHROPIC_API_KEY: CONTRACT 4.5 requires 503 service_unavailable before the
    # stream opens (not counted against the limit). Accept exactly that, report the timing as skipped.
    no_key = a.expect == "real" and not os.environ.get("ANTHROPIC_API_KEY")
    if no_key and resp.status == 503:
        try:
            code = json.loads(out["body"])["error"]["code"]
        except (ValueError, KeyError, TypeError):
            code = None
        if code == "service_unavailable":
            print("SKIPPED timing: no API key; got 503 service_unavailable before the stream, as the contract requires")
            sys.exit(0)
    sys.exit(f"FAIL: HTTP {resp.status}" if a.expect else 0)

event = None
while True:
    line = resp.readline()  # returns as soon as a full line arrived (chunked decoding included)
    if not line:
        break
    line = line.decode().rstrip("\r\n")
    if line.startswith("event:"):
        event = line[6:].strip()
    elif line == "" and event:
        out["events"].append({"event": event, "t": round(time.monotonic() - t0, 3)})
        event = None
out["total_s"] = round(time.monotonic() - t0, 3)
out["first_event_s"] = out["events"][0]["t"] if out["events"] else None
print(json.dumps(out))

if a.expect:
    # Stub: meta at once, then one event per second for >= 3 s. If anything buffered the
    # stream, all events would arrive together at the end.
    # Real: if the stream lasted >= 3 s, meta must have arrived well before the end.
    ev = [e["event"] for e in out["events"]]
    problems = []
    if not (out["content_type"] or "").startswith("text/event-stream"):
        problems.append(f"content type {out['content_type']}")
    if not ev or ev[0] != "meta":
        problems.append(f"first event {ev[:1]} (want meta)")
    if not ev or ev[-1] not in ("done", "error"):
        problems.append(f"last event {ev[-1:]} (want done or error)")
    if problems:
        sys.exit("FAIL: " + "; ".join(problems))
    span = out["total_s"] - out["first_event_s"]
    if a.expect == "stub":
        if out["first_event_s"] >= 1.5 or span < 3.0:
            sys.exit(f"FAIL: buffered: meta after {out['first_event_s']}s, last event {span:.2f}s later")
        print(f"meta after {out['first_event_s']}s, last event {span:.2f}s later")
    elif out["total_s"] >= 3:
        if span < 2.0:
            sys.exit(f"FAIL: buffered: stream took {out['total_s']}s, meta only {span:.2f}s before the end")
        print(f"meta after {out['first_event_s']}s, stream ended {span:.2f}s later; {len(ev)} events, last {ev[-1]}")
    else:
        print(f"SKIPPED timing: stream lasted only {out['total_s']}s (no API key?); events {ev}")
