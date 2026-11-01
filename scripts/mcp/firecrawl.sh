#!/usr/bin/env bash
# Firecrawl MCP server (stdio).
# Key source: FIRECRAWL_API_KEY env var (e.g. set in the cloud environment settings),
# or else ~/.config/vani-web-tools/firecrawl.env. An empty value in the file never overrides the env var.
ENV_FILE="${FIRECRAWL_ENV_FILE:-$HOME/.config/vani-web-tools/firecrawl.env}"
if [ -z "${FIRECRAWL_API_KEY:-}" ] && [ -f "$ENV_FILE" ]; then set -a; . "$ENV_FILE"; set +a; fi
if [ -z "${FIRECRAWL_API_KEY:-}" ]; then
  unset FIRECRAWL_API_KEY
  echo "FIRECRAWL_API_KEY not set (env var or $ENV_FILE); keyless mode" >&2
fi
# Route Node fetch through the HTTPS proxy when one is configured (Node >= 22.21)
export NODE_USE_ENV_PROXY="${NODE_USE_ENV_PROXY:-1}"
exec firecrawl-mcp
