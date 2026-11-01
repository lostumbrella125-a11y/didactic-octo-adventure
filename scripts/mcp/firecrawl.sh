#!/usr/bin/env bash
# Firecrawl MCP server (stdio). Reads FIRECRAWL_API_KEY from ~/.config/vani-web-tools/firecrawl.env
ENV_FILE="${FIRECRAWL_ENV_FILE:-$HOME/.config/vani-web-tools/firecrawl.env}"
if [ -f "$ENV_FILE" ]; then set -a; . "$ENV_FILE"; set +a; fi
if [ -z "${FIRECRAWL_API_KEY:-}" ]; then
  echo "FIRECRAWL_API_KEY not set (expected in $ENV_FILE)" >&2
fi
# Route Node fetch through the HTTPS proxy when one is configured (Node >= 22.21)
export NODE_USE_ENV_PROXY="${NODE_USE_ENV_PROXY:-1}"
exec firecrawl-mcp
