"""Container health check: GET http://127.0.0.1:$PORT/health must answer 200 with status "ok".

Used by the Dockerfile HEALTHCHECK and the compose healthcheck. Standard library only, and it
ignores any proxy environment variables.
"""

import json
import os
import sys
import urllib.request

url = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}/health"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(url, timeout=4) as resp:
        body = json.load(resp)
        ok = resp.status == 200 and body.get("status") == "ok"
except Exception as e:  # connection refused, 503, bad JSON, timeout
    print(f"unhealthy: {e}", file=sys.stderr)
    sys.exit(1)
if not ok:
    print(f"unhealthy: {body}", file=sys.stderr)
sys.exit(0 if ok else 1)
