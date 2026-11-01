"""Minimal stdio MCP server on top of Crawl4AI (free, local scraping).

Tools:
  crawl_url           - one page -> clean markdown
  crawl_site          - BFS crawl of a site -> markdown per page
  extract_structured  - CSS-schema extraction -> JSON (no LLM needed)
  youtube_transcript  - transcript text for a YouTube video

Run via scripts/mcp/crawl4ai.sh (uses the crawl4ai uv tool's Python).
"""

from __future__ import annotations

import json
import os
import re
import sys
from contextlib import redirect_stdout

from mcp.server.fastmcp import FastMCP

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
from crawl4ai.deep_crawling import BFSDeepCrawlStrategy
from crawl4ai.extraction_strategy import JsonCssExtractionStrategy

mcp = FastMCP("crawl4ai")
_crawler: AsyncWebCrawler | None = None
MAX_CHARS = int(os.environ.get("CRAWL4AI_MAX_CHARS", "60000"))


async def crawler() -> AsyncWebCrawler:
    global _crawler
    if _crawler is None:
        cfg = BrowserConfig(headless=True, verbose=False, extra_args=["--no-sandbox"])
        _crawler = AsyncWebCrawler(config=cfg)
        # stdout is the MCP channel; keep crawl4ai's console output off it
        with redirect_stdout(sys.stderr):
            await _crawler.start()
    return _crawler


def _md(result) -> str:
    md = result.markdown
    if md is None:
        return ""
    return str(getattr(md, "fit_markdown", None) or getattr(md, "raw_markdown", None) or md)


def _clip(text: str, limit: int = MAX_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n\n[truncated, {len(text) - limit} more chars]"


@mcp.tool()
async def crawl_url(url: str, css_selector: str | None = None, wait_for: str | None = None) -> str:
    """Fetch one page with a real headless browser and return clean markdown.

    css_selector: optional CSS selector to limit content.
    wait_for: optional 'css:<selector>' or 'js:<expr>' to wait for before capture.
    """
    c = await crawler()
    cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, css_selector=css_selector, wait_for=wait_for, verbose=False)
    with redirect_stdout(sys.stderr):
        r = await c.arun(url, config=cfg)
    if not r.success:
        return f"Failed: {r.error_message}"
    return _clip(f"# {r.metadata.get('title', '') if r.metadata else ''}\nURL: {r.url}\n\n{_md(r)}")


@mcp.tool()
async def crawl_site(url: str, max_pages: int = 20, max_depth: int = 2, include_external: bool = False) -> str:
    """Breadth-first crawl starting at url; returns markdown for each page found."""
    c = await crawler()
    cfg = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        deep_crawl_strategy=BFSDeepCrawlStrategy(
            max_depth=max_depth, max_pages=max_pages, include_external=include_external
        ),
        verbose=False,
    )
    with redirect_stdout(sys.stderr):
        results = await c.arun(url, config=cfg)
    if not isinstance(results, list):
        results = [results]
    per_page = max(2000, MAX_CHARS // max(1, len(results)))
    parts = []
    for r in results:
        body = _md(r) if r.success else f"Failed: {r.error_message}"
        parts.append(f"## {r.url}\n\n{_clip(body, per_page)}")
    return _clip(f"Crawled {len(results)} page(s)\n\n" + "\n\n---\n\n".join(parts))


@mcp.tool()
async def extract_structured(url: str, schema: dict) -> str:
    """Extract structured JSON from a page with a CSS schema (no LLM).

    schema example:
      {"name": "items", "baseSelector": "div.product",
       "fields": [{"name": "title", "selector": "h2", "type": "text"},
                  {"name": "link", "selector": "a", "type": "attribute", "attribute": "href"}]}
    """
    c = await crawler()
    cfg = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS, extraction_strategy=JsonCssExtractionStrategy(schema), verbose=False
    )
    with redirect_stdout(sys.stderr):
        r = await c.arun(url, config=cfg)
    if not r.success:
        return f"Failed: {r.error_message}"
    try:
        return _clip(json.dumps(json.loads(r.extracted_content or "[]"), indent=2, ensure_ascii=False))
    except ValueError:
        return _clip(r.extracted_content or "")


def _video_id(video: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", video)
    return m.group(1) if m else video.strip()


@mcp.tool()
def youtube_transcript(video: str, languages: list[str] | None = None, timestamps: bool = False) -> str:
    """Get a YouTube video's transcript. video: URL or 11-char id. languages: preference order, e.g. ["en","de"]."""
    from youtube_transcript_api import YouTubeTranscriptApi

    fetched = YouTubeTranscriptApi().fetch(_video_id(video), languages=languages or ["en"])
    if timestamps:
        lines = [f"[{int(s.start // 60):02d}:{int(s.start % 60):02d}] {s.text}" for s in fetched]
    else:
        lines = [s.text for s in fetched]
    return _clip("\n".join(lines))


if __name__ == "__main__":
    mcp.run()
