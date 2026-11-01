# Deploying the Gita chatbot

The backend runs as three Docker Compose services:

| service | what | ports |
|---|---|---|
| `caddy` | Reverse proxy. HTTPS with automatic certificates, streams SSE unbuffered (`flush_interval -1`), no timeout on long answers, holds requests for up to 30 s while the backend restarts | publishes **80** and **443** (tcp + udp for HTTP/3), nothing else |
| `backend` | FastAPI app `gita_server.app:app` (uvicorn, port 8000, reachable only from Caddy), non-root user `app` (uid 10001). Verse DB read-only inside the image; embedding model (BAAI/bge-small-en-v1.5) baked into the image | none (`expose` only) |
| `backup` | Same image. Backs up the users DB once a day with SQLite's online backup API, keeps the newest 7 | none |

Volumes: `users_data` (users DB `/data/users.sqlite`, data-issue reports), `backups`,
`caddy_data` (certificates and Caddy's local CA), `caddy_config`.

Files: `Dockerfile`, `docker-compose.yml`, `.env.example`, `deploy/caddy/` (Caddyfile and the
`production` / `local` site definitions), `deploy/backup.py`, `deploy/healthcheck.py`,
`deploy/local-up.sh`, `deploy/backup-now.sh`, `deploy/restore.sh`, `deploy/test/` (verification
harness).

> **Warning:** `docker compose down -v` deletes the volumes, which means the users DB, its backups
> and the certificates. Use `docker compose down` (no `-v`) to stop the stack.

---

## 1. Local mode (one command)

Needs Docker with the Compose plugin, and free ports 80 and 443.

```bash
./deploy/local-up.sh
```

On the first run it copies `.env.example` to `.env` (local defaults: `DOMAIN=localhost`,
`CADDY_MODE=local`), generates a random `JWT_SECRET`, builds the image (the first build takes a
few minutes and downloads about 130 MB for the embedding model) and waits until everything is
healthy. Without the script: `cp .env.example .env`, set `JWT_SECRET` (`openssl rand -hex 32`),
then `docker compose up -d --build`.

Put your `ANTHROPIC_API_KEY` in `.env` for real answers, then `docker compose up -d`. Without it,
the app works (sign-up, profile, history) but questions end with `service_unavailable`.

| URL | for |
|---|---|
| `https://localhost` | browser, curl. Certificate from Caddy's local CA (see below) |
| `http://localhost` | redirects to https |
| `http://10.0.2.2` | **Android emulator** (10.0.2.2 is the emulator's name for your computer). Plain http on port 80 |
| `http://<your-computer's-LAN-IP>` | a real phone on the same Wi-Fi |

In local mode, Caddy serves plain http on port 80 for any host name other than `DOMAIN`, so the
emulator and phones work without certificates. The Android debug build needs
`"api_base_url": "http://10.0.2.2"` (port 80, not 8000: the backend's port is not published) and
must allow cleartext traffic to that host. Never use `CADDY_MODE=local` on a public server.

Trusting the local certificate (optional, to avoid `curl -k` and browser warnings):

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-local-root.crt
curl --cacert caddy-local-root.crt https://localhost/health
# Or install it: macOS Keychain Access (trust "Always"), Ubuntu:
#   sudo cp caddy-local-root.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates
```

Stop: `docker compose down`. Start again: `docker compose up -d` (or `./deploy/local-up.sh`).

---

## 2. Server setup (fresh Ubuntu 24.04 VM)

Minimum: 1 vCPU, 2 GB RAM (the embedding model and the ONNX runtime need about 500 MB), 10 GB disk.

### 2.1 Docker

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"     # log out and back in, then:
docker run --rm hello-world
```

Docker starts on boot, and the services have `restart: unless-stopped`, so the stack comes back
after a reboot.

### 2.2 Firewall

Allow only SSH, HTTP and HTTPS:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443        # tcp and udp (HTTP/3)
sudo ufw enable
sudo ufw status verbose
```

Docker writes its own iptables rules for published ports, which bypass ufw. That is why only
Caddy publishes ports (80, 443) and the backend has none: nothing else is reachable from outside
whatever ufw says. Don't add `ports:` to the backend. Also open 80/443 in your cloud provider's
firewall / security group if it has one.

### 2.3 DNS

Create an `A` record (and `AAAA` if the VM has IPv6) for your domain, e.g.
`gita.example.com → <VM public IP>`. Check before starting: `dig +short gita.example.com`.
Let's Encrypt validates through port 80 (HTTP-01) or 443 (TLS-ALPN-01), so DNS must point at the
VM and both ports must be open when Caddy starts.

### 2.4 Code and configuration

```bash
git clone <repo-url> gita && cd gita
cp .env.example .env
chmod 600 .env
nano .env
```

Set at least:

```ini
ANTHROPIC_API_KEY=sk-ant-...
JWT_SECRET=<output of: openssl rand -hex 32>
DOMAIN=gita.example.com
CADDY_MODE=production
ACME_EMAIL=you@yourdomain.org      # real address; Let's Encrypt rejects example.com addresses
```

Every variable is explained in `.env.example`. Compose refuses to start without `JWT_SECRET` or
`DOMAIN`; Caddy refuses to start in production mode without `ACME_EMAIL`. `.env` is git-ignored;
never commit it.

### 2.5 Start

```bash
docker compose up -d --build --wait
docker compose ps                         # backend "(healthy)", caddy and backup "Up"
curl -fsS https://gita.example.com/health
```

The first build takes a few minutes. Caddy gets the certificate within seconds of starting; watch
it with `docker compose logs -f caddy`.

---

## 3. Operating

### Health check

`GET /health` (public, no auth) answers `200 {"status": "ok", ...}` when both databases can be
read, `503` otherwise. The backend container's health check calls it every 15 s
(`deploy/healthcheck.py`); Caddy starts only once the backend is healthy.

```bash
curl -fsS https://gita.example.com/health
docker inspect -f '{{.State.Health.Status}}' $(docker compose ps -q backend)
```

For outside monitoring, point an uptime checker (UptimeRobot, Healthchecks, ...) at
`https://<DOMAIN>/health`.

### Logs

```bash
docker compose logs -f                 # everything
docker compose logs -f backend         # app log + one JSON line per answer (logger gita.answers)
docker compose logs --since 1h caddy   # access log (JSON)
docker compose logs backup             # backup runs
```

Logs are rotated by Docker (10 MB x 5 files per service).

### Update (new version from git)

```bash
cd gita
git pull
docker compose build backend backup      # build while the old version keeps serving
docker compose up -d --wait              # recreates only what changed
docker compose ps && curl -fsS https://gita.example.com/health
docker image prune -f                    # optional: remove old images
```

Downtime is the few seconds the new backend needs to start. Caddy holds new requests during that
time (up to 30 s) instead of failing them, so clients normally see a slower response, not an
error. Answers that are streaming at the moment of the restart are cut (the app shows an error and
the user can ask again); update at a quiet time. To take a backup first: `./deploy/backup-now.sh`.

Rollback: `git checkout <previous-commit>` and repeat the build and `up` steps. A DB schema change
by the new version may need a restore (see below) to go back.

### Backups

The `backup` service backs up `/data/users.sqlite` every day at `BACKUP_TIME` (UTC, default
03:30) into the `backups` volume as `users-YYYYMMDD-HHMMSS.sqlite`, checks each copy with
`PRAGMA integrity_check`, and keeps the newest `BACKUP_KEEP` (default 7). It uses SQLite's online
backup API, so the backend keeps running.

```bash
./deploy/restore.sh --list                # list backups, newest first
./deploy/backup-now.sh                    # extra backup right now
./deploy/backup-now.sh ./backups-copy     # ... and copy all backups to ./backups-copy on the host
```

The backups volume is on the same disk as the DB. For off-site copies, run
`./deploy/backup-now.sh /some/dir` from cron and sync that folder elsewhere, e.g.:

```cron
45 3 * * * cd /home/ubuntu/gita && ./deploy/backup-now.sh /home/ubuntu/gita-backups >> /home/ubuntu/gita-backups/cron.log 2>&1
```

(`backup-now.sh` also rotates the volume's copies; the host folder keeps everything it was given, so
prune it yourself.)

### Restore

```bash
./deploy/restore.sh --list
./deploy/restore.sh latest                          # or a file name from the list
curl -fsS https://gita.example.com/health
```

`restore.sh` stops the backend, checks the backup, saves the current DB as
`pre-restore-<time>.sqlite` in the backups volume (a raw `.corrupt` copy if it can't be read),
replaces the DB, starts the backend and waits until it is healthy. Everything written after the
backup (new users, conversations) is lost.

Restoring on a new server: set up the server as above and start the stack once, then copy the
backup file into the backups volume and restore it:

```bash
docker compose cp ./users-20261101-033000.sqlite backup:/backups/
./deploy/restore.sh users-20261101-033000.sqlite
```

Manual restore without the script: `docker compose stop backend`, then
`docker compose run --rm --no-deps backup python /app/deploy/backup.py --restore <name>`, then
`docker compose up -d --wait backend`.

### Changing JWT_SECRET

Tokens are signed with `JWT_SECRET` and last `JWT_TTL_DAYS` (30). Changing the secret
invalidates every issued token: all users are logged out and must log in again (the app gets
`401` and returns to the login screen). No data is lost. Do it if the secret may have leaked:

```bash
sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/" .env
docker compose up -d --wait backend
```

Rotating `ANTHROPIC_API_KEY` works the same way and logs nobody out.

### Certificates

Caddy renews certificates automatically, about 30 days before they expire. They live in the
`caddy_data` volume; keep it (deleting it means new certificates, and Let's Encrypt limits how
many you can get per week). Changing `DOMAIN` only needs `docker compose up -d caddy` once DNS for
the new name points at the server.

---

## 4. Verifying the deployment

`deploy/test/verify.sh` runs the full check on a machine with Docker and free ports 80/443, in its
own compose project (`gita-verify`, its own env file; it doesn't touch `.env`) and removes its
containers and volumes at the end:

```bash
deploy/test/verify.sh            # with the stub server in deploy/test/stub_server
deploy/test/verify.sh --real     # with the real server/ (add ANTHROPIC_API_KEY for a full answer)
```

It checks: compose config valid and fails without `JWT_SECRET`; build; backend healthy;
non-root uid; only Caddy publishes ports, only 80/443; verse DB read-only; embedding model works
offline; `/health` through Caddy over https (verified against Caddy's local CA) and plain http
(emulator case); SSE through Caddy arrives event by event, not buffered; no failed requests while
the backend is recreated; a marker row survives 9 backup runs (7 kept), a corrupted DB and
`restore.sh latest`; in `--real` mode also signup before the backup and login after the restore.

Behind a TLS-intercepting proxy (`HTTPS_PROXY` set and `BUILD_CA_FILE` pointing at its CA
bundle), it adds `deploy/test/compose.build-proxy.yml` so the build can reach PyPI and Hugging
Face.

---

## 5. Troubleshooting

| Symptom | Check / fix |
|---|---|
| `required variable JWT_SECRET is missing a value` | Set `JWT_SECRET` in `.env` (≥ 32 chars). Same for `DOMAIN` |
| Backend stays `unhealthy` / restarts | `docker compose logs backend`. Run the check by hand: `docker compose exec backend python /app/deploy/healthcheck.py`. A `503` from `/health` names the failing DB in `checks` |
| `users_db: error` | Volume permissions or a corrupt DB. `docker compose exec backend ls -l /data`; restore a backup |
| Caddy keeps restarting, log says `wrong argument count ... 'tls'` | `ACME_EMAIL` is empty while `CADDY_MODE=production` |
| No certificate / `challenge failed` / `NXDOMAIN` in Caddy log | DNS doesn't point at the server yet, or ports 80/443 closed in ufw or the cloud firewall. Fix it, then `docker compose restart caddy`. Too many attempts hit Let's Encrypt's rate limit; wait an hour |
| `502` from Caddy | Backend down for more than 30 s: `docker compose ps`, `docker compose logs backend` |
| Answers arrive all at once in the app | Something between the app and Caddy buffers (a CDN or another proxy). Caddy itself flushes every event; check with `python3 deploy/test/sse_check.py https://<DOMAIN>/v1/ask --token <jwt>` |
| Answers cut off after a while | Another proxy/load balancer in front with a short timeout; Caddy has none for responses |
| Every question ends with `service_unavailable` | `ANTHROPIC_API_KEY` missing or invalid: set it, `docker compose up -d backend` |
| `bind: address already in use` on 80/443 | Another web server (nginx, apache) is running: `sudo ss -ltnp 'sport = :80'`, stop or remove it |
| Android emulator can't connect | Use `http://10.0.2.2` (port 80) in local mode, and allow cleartext for it in the debug build |
| Disk full | `docker system df`; `docker image prune -f`; logs are capped per service |
| Everybody logged out | `JWT_SECRET` changed (see above) |
