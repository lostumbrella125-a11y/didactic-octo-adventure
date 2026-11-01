#!/usr/bin/env bash
# Installs the web-tool MCP servers used by .mcp.json. Safe to re-run; skips what is present.
#   playwright      -> @playwright/mcp          (npm, global)
#   chrome-devtools -> chrome-devtools-mcp      (npm, global)
#   firecrawl       -> firecrawl-mcp            (npm, global)
#   browser-use     -> browser-use[cli]         (uv tool)
#   crawl4ai        -> crawl4ai + local server  (uv tool, scripts/mcp/crawl4ai_server.py)
# All browsers use the preinstalled Chromium at /opt/pw-browsers (no `playwright install`).
set -euo pipefail

PLAYWRIGHT_MCP_VERSION=0.0.84
CHROME_DEVTOOLS_MCP_VERSION=1.12.0
FIRECRAWL_MCP_VERSION=3.36.0
BROWSER_USE_VERSION=0.13.14
CRAWL4AI_VERSION=0.9.5
# Must match the Chromium build in /opt/pw-browsers (chromium-1243 <-> playwright 1.63.0)
PLAYWRIGHT_PY_VERSION=1.63.0

log() { echo "[setup-web-tools] $*" >&2; }

npm_pkgs=()
command -v playwright-mcp      >/dev/null || npm_pkgs+=("@playwright/mcp@$PLAYWRIGHT_MCP_VERSION")
command -v chrome-devtools-mcp >/dev/null || npm_pkgs+=("chrome-devtools-mcp@$CHROME_DEVTOOLS_MCP_VERSION")
command -v firecrawl-mcp       >/dev/null || npm_pkgs+=("firecrawl-mcp@$FIRECRAWL_MCP_VERSION")
if [ ${#npm_pkgs[@]} -gt 0 ]; then
  log "npm install -g ${npm_pkgs[*]}"
  npm install -g --no-fund --no-audit "${npm_pkgs[@]}" >&2
fi

if ! command -v uv >/dev/null; then
  log "installing uv"
  python3 -m pip install --quiet uv >&2
fi

if [ ! -x "$HOME/.local/share/uv/tools/browser-use/bin/python" ]; then
  log "uv tool install browser-use"
  uv tool install "browser-use[cli]==$BROWSER_USE_VERSION" >&2
fi

if [ ! -x "$HOME/.local/share/uv/tools/crawl4ai/bin/python" ]; then
  log "uv tool install crawl4ai"
  uv tool install --python 3.12 "crawl4ai==$CRAWL4AI_VERSION" \
    --with "mcp>=1.10,<2" --with "youtube-transcript-api>=1.2,<2" \
    --with "playwright==$PLAYWRIGHT_PY_VERSION" >&2
fi

# Firecrawl key file. Without a key only keyless scrape/search work.
mkdir -p "$HOME/.config/vani-web-tools"
if [ ! -f "$HOME/.config/vani-web-tools/firecrawl.env" ]; then
  printf 'FIRECRAWL_API_KEY=%s\n' "${FIRECRAWL_API_KEY:-}" > "$HOME/.config/vani-web-tools/firecrawl.env"
  chmod 600 "$HOME/.config/vani-web-tools/firecrawl.env"
fi

log "done"
