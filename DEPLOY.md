# Deploying the Gita chatbot to your own server

This guide takes you from an empty server to a live chatbot at `https://your-domain`, step by step.
You copy each grey box, paste it into the server's terminal, press Enter, and check that you see
what the step says you should see.

Written for: **Ubuntu 24.04**, **2 vCPU / 4 GB RAM**, at least **20 GB disk**, and a domain you own.

**Pasting tips**

- Paste one grey box at a time and wait until it finishes (you get the prompt `$` back).
- In most terminals, paste is **right-click** or **Ctrl+Shift+V** (Ctrl+V often doesn't work).
- Wherever you see `gita.example.com`, type **your own domain** instead.
- If a box asks a question, type the answer and press Enter.
- If something prints an error, stop and go to [If something breaks](#if-something-breaks).

---

## Step 1. Gather what you need

Before you start, have these ready:

1. **The server's IP address** (from your cloud provider's dashboard), e.g. `203.0.113.10`.
2. **SSH access** to the server: the username (often `ubuntu` or `root`) and a password or key.
3. **Your domain**, and a login to the website where you manage its DNS (where you bought it, or
   Cloudflare).
4. **A new Anthropic API key**, only for this server:
   - Go to <https://console.anthropic.com> → **API Keys** → **Create Key**, name it
     `gita-production`, and copy it (starts with `sk-ant-`). You only see it once; keep it in a
     password manager.
   - Under **Limits**, set a monthly spend limit you're comfortable with.
   - Don't reuse a key you used for testing. If this key ever leaks, delete it in the console and
     follow [Change the API key](#change-the-api-key).
5. **An email address** you read. The certificate service (Let's Encrypt) sends warnings there.

## Step 2. Point your domain at the server (DNS)

On your DNS provider's website, add this record:

| Type | Name / Host | Value / Points to | TTL |
|---|---|---|---|
| `A` | `gita` (for `gita.yourdomain.com`), or `@` to use the bare `yourdomain.com` | your server's IP, e.g. `203.0.113.10` | Auto / 300 |

- If your provider shows an IPv6 address for the server, also add an `AAAA` record with the same
  name and the IPv6 address. If not, skip it. Don't add an `AAAA` record that points somewhere else.
- **Cloudflare users:** click the orange cloud so it turns **grey ("DNS only")**. The orange proxy
  breaks the certificate setup and makes answers arrive all at once instead of word by word.

DNS changes usually work within 5 minutes, sometimes up to an hour. You'll check it in step 7.

## Step 3. Connect to the server

On your own computer, open a terminal (Mac: **Terminal**; Windows: **PowerShell**) and type, with
your username and IP:

```bash
ssh ubuntu@203.0.113.10
```

Type `yes` if it asks about a fingerprint. You're in when the prompt shows the server's name.
Every step from here on is typed **on the server**.

## Step 4. Install Docker

Docker runs the chatbot and everything around it. Paste this whole box at once:

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git openssl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Now **log out and back in** so the change takes effect:

```bash
exit
```

Then reconnect with the same `ssh` command as in step 3, and test:

```bash
docker run --rm hello-world
```

✅ You should see `Hello from Docker!`.

## Step 5. Turn on the firewall

This allows only SSH (so you can log in), and web traffic on ports 80 and 443:

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443
sudo ufw --force enable
sudo ufw status
```

✅ You should see `Status: active` and the three rules.

If your cloud provider has its own firewall ("security group", "firewall rules"), open ports
**22, 80 and 443** there too.

## Step 6. Download the chatbot code

```bash
cd ~
git clone https://github.com/lostumbrella125-a11y/didactic-octo-adventure.git gita
cd ~/gita
ls
```

✅ You should see files including `DEPLOY.md` and `docker-compose.yml`.

If it asks for a username and password, the repository is private: enter your GitHub username,
and as the password a **personal access token** (GitHub → Settings → Developer settings →
Personal access tokens → Fine-grained → only this repository, permission *Contents: Read-only*).

## Step 7. Check that DNS is ready

```bash
curl -4 -s https://ifconfig.me; echo "   <- this server's IP"
getent ahostsv4 gita.example.com | head -n 1
```

✅ Both lines should show the **same IP address**. If the second line is empty or shows a
different address, wait 10 minutes and try again. Don't continue until they match: the
certificate in step 9 needs it.

## Step 8. Create the settings file (.env)

This box asks you three questions and writes the production settings. It also creates a new
random secret for login tokens (`JWT_SECRET`) and sets the limit to **30 questions per user per
day**.

```bash
cd ~/gita
cp .env.example .env
chmod 600 .env
read -rp "Your domain (e.g. gita.example.com): " MYDOMAIN
read -rp "Your email (for certificate warnings): " MYEMAIL
read -rsp "Your NEW Anthropic API key (nothing shows while you paste, that's normal): " MYKEY; echo
sed -i \
  -e "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=$MYKEY|" \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(openssl rand -hex 32)|" \
  -e "s|^DOMAIN=.*|DOMAIN=$MYDOMAIN|" \
  -e "s|^CADDY_MODE=.*|CADDY_MODE=production|" \
  -e "s|^ACME_EMAIL=.*|ACME_EMAIL=$MYEMAIL|" \
  -e "s|^RATE_LIMIT_PER_DAY=.*|RATE_LIMIT_PER_DAY=30|" \
  .env
unset MYKEY
```

Check it (this doesn't print your secrets):

```bash
cd ~/gita
grep -E '^(DOMAIN|CADDY_MODE|ACME_EMAIL|RATE_LIMIT_PER_DAY)=' .env
grep -q '^ANTHROPIC_API_KEY=sk-ant-' .env && echo "API key: set" || echo "API key: MISSING"
grep -qE '^JWT_SECRET=[0-9a-f]{64}$' .env && echo "JWT secret: set" || echo "JWT secret: MISSING"
```

✅ You should see your domain, `CADDY_MODE=production`, your email,
`RATE_LIMIT_PER_DAY=30`, `API key: set` and `JWT secret: set`.

If something is wrong, run the step 8 box again. To edit by hand: `nano .env`, change the line,
then **Ctrl+O**, **Enter**, **Ctrl+X** to save and exit.

> `.env` holds your secrets. Never share it, paste it into a chat, or commit it to git.

## Step 9. Start the chatbot (and HTTPS)

```bash
cd ~/gita
docker compose up -d --build --wait
```

The first time takes **5–10 minutes** (it downloads and builds everything). It's finished when the
prompt comes back.

```bash
docker compose ps
```

✅ You should see three services: `backend` **(healthy)**, `caddy` **Up**, `backup` **Up**.

**HTTPS is automatic.** The `caddy` service gets a free certificate from Let's Encrypt for your
domain within a minute of starting, renews it by itself, and sends anyone who types `http://` to
`https://`. You don't need to do anything. To watch it happen:

```bash
docker compose logs caddy | grep -iE "certificate obtained|error" | tail -n 5
```

✅ `certificate obtained successfully` means HTTPS is ready. If you see errors about a
"challenge", DNS or the firewall isn't right yet: recheck steps 2, 5 and 7, then run
`docker compose restart caddy`.

## Step 10. Run the post-deploy check

```bash
cd ~/gita
./scripts/post-deploy-check.sh
```

It tests the live site from the outside and prints **PASS** or **FAIL** for each item:

1. The health page answers "ok".
2. HTTPS works with a valid certificate.
3. `http://` redirects to `https://`.
4. Sign-up creates a new (test) account.
5. Log-in works.
6. One real question gets a full answer. This uses the API, so it costs a few cents.
7. The daily limit is 30.

It deletes its test account at the end. It can take up to 2 minutes.

✅ Last line: `ALL PASSED`. You're live: point the app at `https://gita.example.com`.

If anything says FAIL, the line under it says why; see [If something breaks](#if-something-breaks).
You can run this check any time, for example after an update.

## Step 11. Backups (already running)

You don't need to set anything up. The `backup` service saves a copy of the user database
**every day at 03:30 UTC**, checks that the copy is good, and keeps the **last 7 days**.

See the backups:

```bash
cd ~/gita
./deploy/restore.sh --list
```

Make an extra backup right now (do this before an update, for example):

```bash
cd ~/gita
./deploy/backup-now.sh
```

**Recommended: keep copies outside Docker too.** The daily backups live on the same disk as the
database, so if the server dies, they die with it. This adds a nightly copy to the folder
`~/gita-backups` (kept for 30 days):

```bash
mkdir -p ~/gita-backups
(crontab -l 2>/dev/null; echo "45 3 * * * cd $HOME/gita && ./deploy/backup-now.sh $HOME/gita-backups >> $HOME/gita-backups/cron.log 2>&1 && find $HOME/gita-backups -name 'users-*.sqlite' -mtime +30 -delete") | crontab -
crontab -l
```

Every week or so, download that folder to your own computer. Run this **on your computer**, not
the server (with your username and IP):

```bash
scp -r ubuntu@203.0.113.10:gita-backups ./gita-backups
```

Many cloud providers also offer automatic disk snapshots for a small fee. Turning those on is
an easy extra safety net.

## Step 12. Updating later

When there's a new version of the chatbot:

```bash
cd ~/gita
./deploy/backup-now.sh
git pull
docker compose build backend backup
docker compose up -d --wait
docker image prune -f
./scripts/post-deploy-check.sh
```

The site keeps working during the build. The switch takes a few seconds; anyone who is getting
an answer at that exact moment sees an error and can ask again, so update at a quiet time.

If the new version is broken, go back to the previous one:

```bash
cd ~/gita
git log --oneline -5
```

Copy the code at the start of the second line (the version before the update), then, using that
code:

```bash
cd ~/gita
git checkout abc1234
docker compose build backend backup
docker compose up -d --wait
```

(When a fixed version comes out, run `git checkout main` and then the update box again.)

---

## If something breaks

Always start with:

```bash
cd ~/gita
docker compose ps
./scripts/post-deploy-check.sh
```

### Look at the logs

```bash
cd ~/gita
docker compose logs --tail 100 backend
docker compose logs --tail 50 caddy
docker compose logs --tail 20 backup
```

To watch live (press **Ctrl+C** to stop watching; the site keeps running):

```bash
cd ~/gita
docker compose logs -f
```

### Restart

Restart everything:

```bash
cd ~/gita
docker compose restart
```

If a service is missing or stopped in `docker compose ps`, start it again:

```bash
cd ~/gita
docker compose up -d --wait
```

Rebooting the server (`sudo reboot`) is also safe: the chatbot starts by itself when the server
comes back.

> **Never run `docker compose down -v`.** The `-v` deletes all user data, the backups and the
> certificates. To stop the site, use `docker compose down` (without `-v`).

### Restore from a backup

Use this if user data is damaged or lost. **Everything since that backup is lost** (new sign-ups
and conversations), so only do it when you need to.

```bash
cd ~/gita
./deploy/restore.sh --list
./deploy/restore.sh latest
./scripts/post-deploy-check.sh
```

To restore an older backup, use its name from the list instead of `latest`, for example
`./deploy/restore.sh users-20261101-033000.sqlite`. Before restoring, the script saves the current
database as `pre-restore-<time>.sqlite`, so you can undo a restore with
`./deploy/restore.sh pre-restore-<time>.sqlite` (the script prints the exact name).

Restoring onto a **new server** (e.g. the old one is gone): do steps 1–10 on the new server,
copy your backup file to it (on your computer:
`scp gita-backups/users-20261101-033000.sqlite ubuntu@NEW-IP:`), then on the new server:

```bash
cd ~/gita
docker compose cp ~/users-20261101-033000.sqlite backup:/backups/
./deploy/restore.sh users-20261101-033000.sqlite
```

### Common problems

| What you see | What to do |
|---|---|
| Check 1 (health) fails, or `backend` isn't "healthy" | `docker compose logs --tail 100 backend`, then `docker compose up -d --wait` |
| Check 2 or 3 (HTTPS) fails | DNS (step 7) or firewall (step 5) isn't right. Fix it, then `docker compose restart caddy` and wait a minute. After many failed tries Let's Encrypt pauses for an hour |
| Check 6 fails with `service_unavailable` | The API key is missing or wrong: see [Change the API key](#change-the-api-key) |
| Check 6 fails with `pipeline_failed` or `timeout` | Anthropic may be busy, or your spend limit is reached (check the console). Try again in a few minutes |
| `JWT_SECRET is not set` or `DOMAIN is not set` | `.env` is missing or incomplete: redo step 8 |
| `address already in use` on port 80 or 443 | Another web server is running: `sudo systemctl disable --now nginx apache2` |
| Everyone got logged out | `JWT_SECRET` was changed. Nobody loses data; they just log in again |
| Answers arrive all at once instead of word by word | Cloudflare's orange cloud is on: switch it to grey (step 2) |
| Disk full | `docker system prune -f` (removes only unused images) |

### Change the API key

```bash
cd ~/gita
read -rsp "New Anthropic API key: " MYKEY; echo
sed -i "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=$MYKEY|" .env; unset MYKEY
docker compose up -d --wait backend
```

Nobody gets logged out. Delete the old key in the Anthropic console.

### Other settings

To change the daily question limit or any other setting, edit `.env` (`nano .env`), then:

```bash
cd ~/gita
docker compose up -d --wait
```

If the login secret (`JWT_SECRET`) may have leaked, make a new one. This logs everyone out:

```bash
cd ~/gita
sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/" .env
docker compose up -d --wait backend
```

---

## Reference (for technical helpers)

**Services** (`docker-compose.yml`):

| service | what | ports |
|---|---|---|
| `caddy` | Reverse proxy (`deploy/caddy/`). Automatic HTTPS, http→https redirect, SSE unbuffered (`flush_interval -1`), no response timeout, holds requests up to 30 s while the backend restarts | 80, 443 (tcp + udp) |
| `backend` | FastAPI `gita_server.app:app` on 8000, non-root uid 10001. Verse DB and embedding model baked into the image | none (`expose` only) |
| `backup` | Same image; `deploy/backup.py --loop`: SQLite online backup at `BACKUP_TIME` UTC, `PRAGMA integrity_check`, keeps `BACKUP_KEEP` | none |

Volumes: `users_data` (`/data/users.sqlite`, data-issue reports), `backups`, `caddy_data`
(certificates; keep it, Let's Encrypt rate-limits new certificates), `caddy_config`. All settings
are documented in `.env.example`. Logs are JSON, rotated by Docker (10 MB × 5 per service);
`backend` logs one `gita.answers` line per answer.

Docker's iptables rules bypass ufw for published ports, which is why only Caddy publishes any.
Don't add `ports:` to `backend`.

**Health:** `GET /health` → `200 {"status":"ok",...}` when both DBs are readable, `503` with the
failing DB under `checks` otherwise. Used by the container health check
(`deploy/healthcheck.py`); point an outside uptime monitor at `https://<DOMAIN>/health`.

**Post-deploy check:** `scripts/post-deploy-check.sh [domain]` (default: `DOMAIN` from `.env`;
expected limit: `RATE_LIMIT_PER_DAY` from `.env`, else 30). Needs `curl` and `python3`. Exit 0 if
everything passed. `BASE_URL=http://127.0.0.1:8000 scripts/post-deploy-check.sh` runs it against a
dev server and skips the HTTPS checks.

**Local mode** (developer laptop): `./deploy/local-up.sh` creates `.env` with `DOMAIN=localhost`,
`CADDY_MODE=local` and a random `JWT_SECRET`, builds and starts the stack. Serves
`https://localhost` with Caddy's local CA (trust it with
`docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-local-root.crt`) and
plain http on port 80 for other host names, e.g. `http://10.0.2.2` for the Android emulator. Never
use `CADDY_MODE=local` on a public server.

**Manual restore:** `docker compose stop backend`;
`docker compose run --rm --no-deps backup python /app/deploy/backup.py --restore <name>`;
`docker compose up -d --wait backend`.

**Full deployment test:** `deploy/test/verify.sh` (stub server) or `deploy/test/verify.sh --real`
runs in its own compose project (`gita-verify`) and checks the build, health, non-root, port
exposure, SSE through Caddy, zero failed requests during a backend recreate, backup rotation and
restore. Behind a TLS-intercepting proxy, set `BUILD_CA_FILE` to its CA bundle.
