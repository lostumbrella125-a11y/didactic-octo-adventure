#!/usr/bin/env bash
# End-to-end check of the deployment: build, start, health (container + through Caddy on http and
# https), non-root, published ports, read-only verse DB, offline embedding model, unbuffered SSE,
# backup + rotation, corrupt + restore, then `docker compose down -v`.
#
#   deploy/test/verify.sh            against the stub server (deploy/test/stub_server)
#   deploy/test/verify.sh --real     against the real server/ (needs server/requirements.txt)
#   options: --keep (leave the stack running), --no-build (reuse the image)
#
# Uses its own compose project ("gita-verify") and a temporary env file, so it never touches
# .env. Ports 80 and 443 on this machine must be free. Real mode: set ANTHROPIC_API_KEY in the
# environment for a full answer stream (without it the stream ends with service_unavailable and
# the unbuffered-timing check is reported as skipped).
#
# Behind a TLS-intercepting build proxy (HTTPS_PROXY set and BUILD_CA_FILE pointing at its CA
# bundle, default /root/.ccr/ca-bundle.crt if present), compose.build-proxy.yml is added.
set -uo pipefail

MODE=stub KEEP=0 BUILD=1
for arg in "$@"; do
  case "$arg" in
    --stub) MODE=stub ;;
    --real) MODE=real ;;
    --keep) KEEP=1 ;;
    --no-build) BUILD=0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
HERE="deploy/test"
PROJECT="gita-verify"
WORK="$(mktemp -d)"
ENV_FILE="$WORK/env"
IMAGE="gita-backend:verify-$MODE"
PASS=0 FAIL=0 FAILED=()

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
ok()   { PASS=$((PASS + 1)); printf '  \033[32mPASS\033[0m %s\n' "$*"; }
bad()  { FAIL=$((FAIL + 1)); FAILED+=("$*"); printf '  \033[31mFAIL\033[0m %s\n' "$*"; }
info() { printf '  .... %s\n' "$*"; }

# ---------------------------------------------------------------- setup ------------------------
FILES=(-f docker-compose.yml)
[ "$MODE" = stub ] && FILES+=(-f "$HERE/compose.stub.yml")
if [ -n "${HTTPS_PROXY:-}" ]; then
  : "${BUILD_CA_FILE:=/root/.ccr/ca-bundle.crt}"
  if [ -f "$BUILD_CA_FILE" ]; then
    export BUILD_CA_FILE
    FILES+=(-f "$HERE/compose.build-proxy.yml")
    PROXY_BUILD=1
  fi
fi
COMPOSE="docker compose -p $PROJECT --env-file $ENV_FILE ${FILES[*]}"
export COMPOSE
dc() { $COMPOSE "$@"; }

{
  grep -vE '^(JWT_SECRET|DOMAIN|CADDY_MODE|BACKEND_IMAGE|BACKUP_KEEP|ANTHROPIC_API_KEY)=' .env.example
  echo "JWT_SECRET=$(openssl rand -hex 32)"
  echo "DOMAIN=localhost"
  echo "CADDY_MODE=local"
  echo "BACKEND_IMAGE=$IMAGE"
  echo "BACKUP_KEEP=7"
  echo "ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-}"
} > "$ENV_FILE"

cleanup() {
  if [ "$KEEP" = 1 ]; then
    echo "Stack left running (--keep). Stop with: $COMPOSE down -v"
  else
    say "Cleanup: docker compose down -v"
    dc down -v --remove-orphans >/dev/null 2>&1 && info "removed containers, networks and volumes"
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

CURL=(curl -sS --noproxy '*' --max-time 30)
health_ok() {  # stdin: JSON body of /health
  python3 -c 'import json,sys; b=json.load(sys.stdin); c=b["checks"]; sys.exit(0 if b["status"]=="ok" and c["users_db"]=="ok" and c["verses_db"]=="ok" and c["verses"]==700 else 1)'
}
sqlq() {  # sqlq SERVICE "python code using con" -> runs against /data/users.sqlite
  dc exec -T "$1" python -c "import sqlite3; con=sqlite3.connect('/data/users.sqlite'); $2"
}

echo "mode=$MODE project=$PROJECT image=$IMAGE files: ${FILES[*]}"

# ---------------------------------------------------------------- 1. config --------------------
say "1. Compose config"
if [ "$MODE" = real ] && [ ! -f server/requirements.txt ]; then
  bad "server/requirements.txt missing (real mode needs the merged server slice)"; exit 1
fi
if dc config -q; then ok "docker compose config is valid"; else bad "docker compose config invalid"; exit 1; fi
grep -v '^JWT_SECRET=' "$ENV_FILE" > "$WORK/env-nojwt"
if out=$(env -u JWT_SECRET docker compose -p "$PROJECT" --env-file "$WORK/env-nojwt" "${FILES[@]}" config -q 2>&1); then
  bad "compose accepted a config without JWT_SECRET"
else
  echo "$out" | grep -q "JWT_SECRET" && ok "compose fails fast without JWT_SECRET: $(echo "$out" | tail -1)" \
    || bad "compose failed without JWT_SECRET but not with the expected message: $out"
fi

# ---------------------------------------------------------------- 2. build + up ----------------
say "2. Build and start"
build() {
  if [ "${PROXY_BUILD:-0}" = 1 ]; then
    # Compose builds through buildx bake, which wants the host-network and CA-file entitlements
    # granted explicitly; hand it compose's own build definition with those grants.
    dc build --print 2>/dev/null \
      | docker buildx bake -f - --allow=network.host --allow=fs.read="$BUILD_CA_FILE" --progress=plain
  else
    dc build --progress=plain
  fi
}
if [ "$BUILD" = 1 ]; then
  if build >"$WORK/build.log" 2>&1; then ok "images built"; else tail -40 "$WORK/build.log"; bad "build failed"; exit 1; fi
fi
if dc up -d --wait --wait-timeout 240 >"$WORK/up.log" 2>&1; then
  ok "stack up; backend healthy (compose --wait)"
else
  cat "$WORK/up.log"; dc ps; dc logs --tail 50; bad "stack did not become healthy"; exit 1
fi
dc ps

# ---------------------------------------------------------------- 3. container checks ----------
say "3. Container checks"
bid=$(dc ps -q backend)
hs=$(docker inspect -f '{{.State.Health.Status}}' "$bid")
[ "$hs" = healthy ] && ok "backend container health: $hs" || bad "backend container health: $hs"
docker inspect -f '{{if .Config.Healthcheck}}{{.Config.Healthcheck.Test}}{{end}}' "$bid" | grep -q healthcheck.py \
  && ok "healthcheck wired: $(docker inspect -f '{{.Config.Healthcheck.Test}}' "$bid")" || bad "no healthcheck on backend"

for svc in backend backup; do
  uid=$(dc exec -T "$svc" id -u | tr -d '\r')
  [ -n "$uid" ] && [ "$uid" != 0 ] && ok "$svc runs as non-root (uid $uid)" || bad "$svc runs as uid '$uid'"
done

published=$(for c in $(dc ps -q); do
  name=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' "$c")
  docker inspect -f '{{range $p, $b := .HostConfig.PortBindings}}{{range $b}}{{$p}}={{.HostPort}} {{end}}{{end}}' "$c" \
    | tr ' ' '\n' | sed "/^$/d; s/^/$name:/"
done | sort)
info "published: $(echo $published)"
if [ "$(echo "$published" | grep -v '^caddy:' | wc -l)" = 0 ] \
   && [ "$(echo "$published" | grep -vE '^caddy:(80/tcp=80|443/tcp=443|443/udp=443)$' | wc -l)" = 0 ]; then
  ok "only caddy publishes ports, only 80/443"
else
  bad "unexpected published ports: $published"
fi
[ -z "$(docker port "$bid")" ] && ok "backend publishes nothing (docker port empty)" || bad "backend publishes: $(docker port "$bid")"

if dc exec -T backend python -c "
import sqlite3, os, sys
p = os.environ['GITA_DB_PATH']
assert not os.access(p, os.W_OK), 'verse DB is writable'
try:
    sqlite3.connect(p).execute('CREATE TABLE x(y)'); sys.exit('write succeeded')
except sqlite3.OperationalError as e:
    print('write refused:', e)
"; then ok "verse DB is read-only for the app user"; else bad "verse DB is writable"; fi

dc exec -T backend sh -c 'test "$USERS_DB_PATH" = /data/users.sqlite && test -f /data/users.sqlite' \
  && ok "users DB at /data/users.sqlite on volume $(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$bid")" \
  || bad "users DB not at /data/users.sqlite"

if out=$(docker run --rm --network none --entrypoint python "$IMAGE" -c \
  "from gita_search.embeddings import embed_query; print(len(embed_query('how to deal with anger')))" 2>&1) \
  && [ "$(echo "$out" | tail -1)" = 384 ]; then
  ok "embedding model baked into the image (query embedded with --network none)"
else
  bad "embedding model not usable offline: $out"
fi

# ---------------------------------------------------------------- 4. through Caddy --------------
say "4. Health through Caddy"
for i in $(seq 1 30); do
  dc exec -T caddy test -f /data/caddy/pki/authorities/local/root.crt && break; sleep 1
done
dc exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > "$WORK/root.crt"
for i in $(seq 1 20); do "${CURL[@]}" --cacert "$WORK/root.crt" -o /dev/null https://localhost/health 2>/dev/null && break; sleep 1; done

body=$("${CURL[@]}" -f --cacert "$WORK/root.crt" https://localhost/health) && echo "$body" | health_ok \
  && ok "https://localhost/health (verified against Caddy's local CA): $body" || bad "https://localhost/health: $body"
body=$("${CURL[@]}" -f -H 'Host: 10.0.2.2' http://127.0.0.1/health) && echo "$body" | health_ok \
  && ok "http://10.0.2.2/health (emulator case, plain http): $body" || bad "http with Host 10.0.2.2: $body"
code=$("${CURL[@]}" -o /dev/null -w '%{http_code} %{redirect_url}' http://localhost/health)
info "http://localhost/health -> $code"
body=$("${CURL[@]}" -fL --cacert "$WORK/root.crt" http://localhost/health) && echo "$body" | health_ok \
  && ok "http://localhost/health (following redirects) ok" || bad "http://localhost/health: $body"
hdr=$("${CURL[@]}" -I --cacert "$WORK/root.crt" https://localhost/health | tr -d '\r' | grep -i '^via:\|^server:' | tr '\n' ' ')
info "response headers: $hdr"

# ---------------------------------------------------------------- 5. SSE --------------------------
say "5. SSE passes through Caddy unbuffered"
TOKEN=""
if [ "$MODE" = real ]; then
  EMAIL="verify-$(date +%s)@example.com"
  resp=$("${CURL[@]}" --cacert "$WORK/root.crt" -H 'Content-Type: application/json' \
    -d "{\"email\":\"$EMAIL\",\"password\":\"verify-password-123\",\"language\":\"en\"}" https://localhost/v1/auth/signup)
  TOKEN=$(echo "$resp" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])' 2>/dev/null)
  [ -n "$TOKEN" ] && ok "signup through Caddy ($EMAIL)" || bad "signup failed: $resp"
fi
for target in "https://localhost/v1/ask|--cacert $WORK/root.crt" "http://127.0.0.1/v1/ask|--host 10.0.2.2"; do
  url=${target%%|*}; opts=${target#*|}
  # shellcheck disable=SC2086
  if python3 "$HERE/sse_check.py" "$url" $opts ${TOKEN:+--token "$TOKEN"} --expect "$MODE" >"$WORK/sse.out" 2>&1; then
    info "$url: $(head -1 "$WORK/sse.out")"
    ok "SSE via $url: $(tail -1 "$WORK/sse.out")"
  else
    info "$url: $(head -1 "$WORK/sse.out")"
    bad "SSE via $url: $(tail -1 "$WORK/sse.out")"
  fi
done

# ---------------------------------------------------------------- 5b. rolling restart -------------
say "5b. Backend recreated (as in an update) while requests keep coming"
( for i in $(seq 1 60); do
    "${CURL[@]}" --max-time 40 --cacert "$WORK/root.crt" -o /dev/null -w '%{http_code}\n' https://localhost/health
    sleep 0.25
  done ) > "$WORK/rolling.out" 2>&1 &
rpid=$!
sleep 2
dc up -d --no-deps --force-recreate --wait --wait-timeout 180 backend >/dev/null 2>&1 || bad "backend recreate failed"
wait "$rpid"
codes=$(sort "$WORK/rolling.out" | uniq -c | tr -s ' ' | tr '\n' ',')
[ "$(grep -cv '^200$' "$WORK/rolling.out")" = 0 ] && ok "no failed requests during the restart (codes: $codes)" \
  || bad "requests failed during the restart (codes: $codes)"

# ---------------------------------------------------------------- 6. backup ----------------------
say "6. Backup and rotation"
MARK="verify-$RANDOM-$(date +%s)"
sqlq backend "con.execute('CREATE TABLE IF NOT EXISTS _deploy_verify(marker TEXT)'); con.execute('INSERT INTO _deploy_verify VALUES (?)', ('$MARK',)); con.commit()" \
  && ok "wrote marker row $MARK into users.sqlite" || bad "could not write marker row"
for i in $(seq 1 9); do
  deploy/backup-now.sh >>"$WORK/backup.log" 2>&1 || { bad "backup run $i failed"; tail -5 "$WORK/backup.log"; }
done
info "$(grep -c 'wrote users-' "$WORK/backup.log") backup runs wrote a file"
listing=$(deploy/restore.sh --list 2>/dev/null)
n=$(echo "$listing" | grep -c '^users-')
echo "$listing" | sed 's/^/        /'
[ "$n" = 7 ] && ok "rotation keeps 7 after 9 runs" || bad "after 9 runs there are $n backups (want 7)"
latest=$(echo "$listing" | head -1 | cut -f1)
dc run --rm --no-deps -T backup python -c "import sqlite3; con=sqlite3.connect('file:/backups/$latest?mode=ro', uri=True); assert con.execute('SELECT count(*) FROM _deploy_verify WHERE marker=?', ('$MARK',)).fetchone()[0] == 1" \
  && ok "latest backup $latest contains the marker row" || bad "marker row not in $latest"
dc exec -T backup sh -c 'ps -o args= 1 2>/dev/null || cat /proc/1/cmdline | tr "\0" " "' | grep -q 'backup.py --loop' \
  && ok "backup service runs the daily loop: $(dc logs --no-log-prefix backup | grep 'daily backup' | tail -1)" || bad "backup service not running the loop"

# ---------------------------------------------------------------- 7. destroy + restore -----------
say "7. Corrupt the users DB, then restore"
sqlq backend "con.execute('INSERT INTO _deploy_verify VALUES (?)', ('after-backup',)); con.commit()"
dc exec -T backend sh -c 'head -c 65536 /dev/urandom > /data/users.sqlite; rm -f /data/users.sqlite-wal /data/users.sqlite-shm'
if sqlq backend "con.execute('SELECT count(*) FROM _deploy_verify').fetchone()" 2>/dev/null; then
  bad "DB still readable after corrupting it"
else
  ok "users DB corrupted (unreadable)"
fi
code=$("${CURL[@]}" -o /dev/null -w '%{http_code}' --cacert "$WORK/root.crt" https://localhost/health)
info "health right after corruption: HTTP $code"
if deploy/restore.sh latest >"$WORK/restore.log" 2>&1; then
  ok "deploy/restore.sh latest succeeded"
else
  bad "deploy/restore.sh failed"
fi
sed 's/^/        /' "$WORK/restore.log"
cnt=$(sqlq backend "print(con.execute('SELECT count(*) FROM _deploy_verify WHERE marker=?', ('$MARK',)).fetchone()[0])" | tr -d '\r')
[ "$cnt" = 1 ] && ok "marker row is back after restore" || bad "marker row missing after restore (count '$cnt')"
cnt=$(sqlq backend "print(con.execute(\"SELECT count(*) FROM _deploy_verify WHERE marker='after-backup'\").fetchone()[0])" | tr -d '\r')
[ "$cnt" = 0 ] && ok "row written after the backup is gone (restored to the backup point)" || bad "unexpected post-backup row count '$cnt'"
dc run --rm --no-deps -T backup sh -c 'ls /backups | grep -E "^pre-restore-"' >/dev/null \
  && ok "corrupt DB kept aside: $(dc run --rm --no-deps -T backup sh -c 'ls /backups | grep pre-restore' | tr '\n' ' ')" || bad "no pre-restore file kept"
body=$("${CURL[@]}" -f --cacert "$WORK/root.crt" https://localhost/health) && echo "$body" | health_ok \
  && ok "health through Caddy ok after restore: $body" || bad "health after restore: $body"
if [ "$MODE" = real ] && [ -n "$TOKEN" ]; then
  resp=$("${CURL[@]}" --cacert "$WORK/root.crt" -H 'Content-Type: application/json' \
    -d "{\"email\":\"$EMAIL\",\"password\":\"verify-password-123\"}" https://localhost/v1/auth/login)
  echo "$resp" | grep -q '"token"' && ok "user signed up before the backup can log in after restore" || bad "login after restore: $resp"
fi

# ---------------------------------------------------------------- summary ------------------------
say "Summary ($MODE): $PASS passed, $FAIL failed"
for f in "${FAILED[@]}"; do echo "  - $f"; done
[ "$FAIL" = 0 ]
