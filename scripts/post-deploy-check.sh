#!/usr/bin/env bash
# Post-deploy check: is the live server working? Prints PASS/FAIL per check and a summary.
#
#   scripts/post-deploy-check.sh                    # uses DOMAIN from .env
#   scripts/post-deploy-check.sh gita.example.com   # or name the domain
#
# Checks, in order:
#   1. /health answers 200 with status "ok"
#   2. HTTPS works with a valid (trusted) certificate
#   3. plain http:// redirects to https://
#   4. sign-up creates a new test account
#   5. log-in with that account works
#   6. one real question gets a full answer (uses the Claude API: costs a few cents)
#   7. the daily question limit matches RATE_LIMIT_PER_DAY in .env (30 if not set)
# At the end it deletes the test account again.
#
# Needs: curl and python3 (both are on Ubuntu). Exit code 0 = all passed, 1 = something failed.
#
# For testing against a dev server without HTTPS:
#   BASE_URL=http://127.0.0.1:8000 scripts/post-deploy-check.sh   (checks 2 and 3 are skipped)
set -uo pipefail

cd "$(dirname "$0")/.."

env_value() {  # env_value NAME -> value from .env, or empty
  [ -f .env ] || return 0
  sed -n "s/^$1=//p" .env | tail -n 1 | tr -d '"'"'"'\r'
}

DOMAIN="${1:-$(env_value DOMAIN)}"
EXPECTED_LIMIT="$(env_value RATE_LIMIT_PER_DAY)"
EXPECTED_LIMIT="${EXPECTED_LIMIT:-30}"
BASE_URL="${BASE_URL:-}"

if [ -z "$BASE_URL" ]; then
  if [ -z "$DOMAIN" ] || [ "$DOMAIN" = "localhost" ]; then
    echo "Usage: $0 your-domain.com   (or set DOMAIN in .env)" >&2
    exit 2
  fi
  BASE_URL="https://$DOMAIN"
fi
BASE_URL="${BASE_URL%/}"

PASSED=0
FAILED=0
pass() { printf '  \033[32mPASS\033[0m  %s\n' "$1"; PASSED=$((PASSED + 1)); }
fail() { printf '  \033[31mFAIL\033[0m  %s\n' "$1"; [ -n "${2:-}" ] && printf '        %s\n' "$2"; FAILED=$((FAILED + 1)); }
skip() { printf '  SKIP  %s\n' "$1"; }

json_get() {  # json_get KEY  (reads JSON on stdin, prints obj[KEY] or nothing)
  python3 -c 'import json,sys
try: v = json.load(sys.stdin)
except Exception: sys.exit(0)
for k in sys.argv[1].split("."):
    v = v.get(k) if isinstance(v, dict) else None
print("" if v is None else v)' "$1"
}

TMP="$(mktemp -d)"
touch "$TMP/health" "$TMP/signup" "$TMP/login" "$TMP/ask" "$TMP/err"
TOKEN=""
show() {  # show FILE... -> first 300 characters of their contents, on one line
  cat "$@" 2>/dev/null | tr '\n' ' ' | head -c 300
}
cleanup() {
  if [ -n "$TOKEN" ]; then
    curl -sS -o /dev/null -X DELETE -H "Authorization: Bearer $TOKEN" "$BASE_URL/v1/me" --max-time 15 || true
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT

echo "Checking $BASE_URL"
echo

# 1. Health ------------------------------------------------------------------------------------
code=$(curl -sS -o "$TMP/health" -w '%{http_code}' --max-time 15 "$BASE_URL/health" 2>"$TMP/err")
status=$(json_get status < "$TMP/health")
if [ "$code" = "200" ] && [ "$status" = "ok" ]; then
  pass "Health endpoint: $BASE_URL/health is ok"
else
  fail "Health endpoint answered '$code' (status: '${status:-none}')" "$(show "$TMP/err" "$TMP/health")"
fi

# 2 + 3. HTTPS ---------------------------------------------------------------------------------
case "$BASE_URL" in
  https://*)
    # curl checks the certificate by default; a self-signed or wrong-name certificate fails here.
    if curl -sS -o /dev/null --max-time 15 "$BASE_URL/health" 2>"$TMP/err"; then
      pass "HTTPS certificate is valid and trusted"
    else
      fail "HTTPS certificate problem" "$(show "$TMP/err")"
    fi
    host="${BASE_URL#https://}"
    loc=$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 15 "http://$host/health" 2>"$TMP/err")
    case "$loc" in
      30[178]" https://"*) pass "http:// redirects to https://" ;;
      *) fail "http:// does not redirect to https:// (got: '${loc:-no answer}')" "$(show "$TMP/err")" ;;
    esac
    ;;
  *)
    skip "HTTPS certificate (BASE_URL is not https)"
    skip "http -> https redirect (BASE_URL is not https)"
    ;;
esac

# 4. Sign-up -----------------------------------------------------------------------------------
EMAIL="deploy-check-$(date +%s)-$RANDOM@example.com"
PASSWORD="check-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')"
BODY="{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}"

code=$(curl -sS -o "$TMP/signup" -w '%{http_code}' --max-time 30 -X POST \
  -H 'Content-Type: application/json' -d "$BODY" "$BASE_URL/v1/auth/signup" 2>"$TMP/err")
TOKEN=$(json_get token < "$TMP/signup")
if [ "$code" = "201" ] && [ -n "$TOKEN" ]; then
  pass "Sign-up works (test account $EMAIL)"
else
  fail "Sign-up answered '$code'" "$(show "$TMP/err" "$TMP/signup")"
fi

# 5. Log-in ------------------------------------------------------------------------------------
code=$(curl -sS -o "$TMP/login" -w '%{http_code}' --max-time 30 -X POST \
  -H 'Content-Type: application/json' -d "$BODY" "$BASE_URL/v1/auth/login" 2>"$TMP/err")
LOGIN_TOKEN=$(json_get token < "$TMP/login")
if [ "$code" = "200" ] && [ -n "$LOGIN_TOKEN" ]; then
  pass "Log-in works"
  TOKEN="$LOGIN_TOKEN"
else
  fail "Log-in answered '$code'" "$(show "$TMP/err" "$TMP/login")"
fi

# 6 + 7. One real question ---------------------------------------------------------------------
if [ -z "$TOKEN" ]; then
  fail "Question not tried (no login token)"
  fail "Daily limit not checked (no login token)"
else
  echo "        asking one question; this can take up to 2 minutes..."
  curl -sS -N --max-time 180 -X POST -o "$TMP/ask" \
    -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
    -d '{"question":"What does the Gita say about doing your duty without worrying about results?"}' \
    "$BASE_URL/v1/ask" 2>"$TMP/err"
  # The answer is a stream of events; the last one is "done" (success) or "error".
  done_data=$(sed -n '/^event: done$/{n;s/^data: //p;}' "$TMP/ask" | tail -n 1)
  answer_len=$(printf '%s' "$done_data" | json_get text | wc -c)
  if [ -n "$done_data" ] && [ "$answer_len" -gt 50 ]; then
    pass "A real question got a full answer ($answer_len characters)"
    limit=$(printf '%s' "$done_data" | json_get usage.daily_limit)
    if [ "$limit" = "$EXPECTED_LIMIT" ]; then
      pass "Daily question limit is $limit"
    else
      fail "Daily question limit is '${limit:-unknown}', expected $EXPECTED_LIMIT"
    fi
  else
    err=$(sed -n '/^event: error$/{n;s/^data: //p;}' "$TMP/ask" | tail -n 1)
    [ -z "$err" ] && err="$(show "$TMP/err" "$TMP/ask")"
    fail "The question did not get an answer" "$err"
    fail "Daily limit not checked (no answer)"
  fi
fi

echo
if [ "$FAILED" -eq 0 ]; then
  printf '\033[32mALL PASSED\033[0m (%d checks). The test account was deleted.\n' "$PASSED"
  exit 0
fi
printf '\033[31m%d FAILED\033[0m, %d passed. See "If something breaks" in DEPLOY.md.\n' "$FAILED" "$PASSED"
exit 1
