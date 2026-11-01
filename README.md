# Web tools (MCP servers)

`.mcp.json` sets up five MCP servers for Claude Code. All of them use the Chromium at `/opt/pw-browsers`.

| Tool | MCP name | Use it for |
|---|---|---|
| Playwright MCP | `playwright` | The default choice: clicking, typing, filling forms, logging in, JavaScript-heavy pages |
| Chrome DevTools MCP | `chrome-devtools` | Everything Playwright does, plus network requests, console logs and performance traces |
| Crawl4AI | `crawl4ai` | Free bulk scraping: page → markdown, whole-site crawl, CSS-schema JSON extraction, YouTube transcripts |
| browser-use | `browser-use` | A second browser driver to try when a site blocks Playwright |
| Firecrawl MCP | `firecrawl` | Hosted scraper that gets past anti-bot checks; can map sites and run searches |

## Setup

```bash
bash scripts/setup-web-tools.sh
```

Running it again only installs what's missing. Then start `claude` in this folder and approve the project MCP servers (`/mcp` shows their status).

**Firecrawl key:** best set `FIRECRAWL_API_KEY` as an environment variable in the cloud environment settings (survives new VMs). Or put it in `~/.config/vani-web-tools/firecrawl.env` (this VM only):

```
FIRECRAWL_API_KEY=fc-...
```

Without a key, only `firecrawl_scrape` and `firecrawl_search` work, and they're rate-limited.

## Notes
- `crawl4ai` runs `scripts/mcp/crawl4ai_server.py`, a small local server built on the `crawl4ai` PyPI package. Its tools are `crawl_url`, `crawl_site`, `extract_structured` and `youtube_transcript`.
- Python Playwright is pinned to 1.63.0 because that version matches the preinstalled Chromium build.
- YouTube often blocks transcript requests from cloud/datacenter IPs. They do work from a home connection.
