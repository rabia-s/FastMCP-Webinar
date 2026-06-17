# -*- coding: utf-8 -*-
"""
FastMCP Demo Server — WebinarDemoServer
=======================================
This file defines the MCP server and its tools.
DO NOT run this directly — demo_agent.py starts it automatically.

Tools exposed:
    web_search   — real web search via Tavily API
    fetch_url    — real URL fetch via httpx
    save_note    — write a text file to /tmp/mcp_notes/
    read_note    — read a saved note file
    list_notes   — list all saved notes
    calculate    — evaluate a math expression safely

Required in .env:
    TAVILY_API_KEY  — get a free key at https://app.tavily.com
                      (free tier: 1000 searches/month)
"""

import json
import math
import os
from pathlib import Path
from dotenv import load_dotenv
import fastmcp

load_dotenv()

mcp = fastmcp.FastMCP("WebinarDemoServer")


# ── Tool 1: Web Search (real — Tavily) ───────────────────────────────────────
@mcp.tool()
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current, real information about any topic.

    Args:
        query: The search query string
        max_results: Number of results to return (default 5, max 10)
    Returns:
        Search results with titles, URLs, and content snippets
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return (
            "ERROR: TAVILY_API_KEY not set in .env\n"
            "Get a free key at https://app.tavily.com (1000 searches/month free)\n"
            "Then add to .env:  TAVILY_API_KEY=tvly-..."
        )
    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            max_results=min(max_results, 10),
            search_depth="basic",
        )
        results = response.get("results", [])
        if not results:
            return f"No results found for: {query}"

        lines = [f"Search results for '{query}':\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. {r.get('title', 'No title')}")
            lines.append(f"   URL: {r.get('url', '')}")
            content = r.get("content", "").strip()
            if content:
                lines.append(f"   {content[:300]}")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"Search error: {e}"


# ── Tool 2: URL Fetch (real — httpx) ─────────────────────────────────────────
@mcp.tool()
def fetch_url(url: str) -> str:
    """Fetch and return the text content of a web page.

    Args:
        url: The URL to fetch
    Returns:
        Page content as plain text (HTML tags stripped)
    """
    try:
        import httpx, re
        headers = {"User-Agent": "Mozilla/5.0 (compatible; DemoAgent/1.0)"}
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
        # Strip HTML tags for readable text
        text = re.sub(r"<[^>]+>", " ", resp.text)
        text = re.sub(r"\s+", " ", text).strip()
        # Return first 3000 chars — enough context without overwhelming the LLM
        if len(text) > 3000:
            text = text[:3000] + f"\n\n[Truncated — full page is {len(resp.text)} chars]"
        return f"Content from {url}:\n\n{text}"
    except Exception as e:
        return f"Fetch error for {url}: {e}"


# ── Tool 3: Save Note ─────────────────────────────────────────────────────────
@mcp.tool()
def save_note(filename: str, content: str) -> str:
    """Save text content to a note file under /tmp/mcp_notes/.

    Args:
        filename: The filename, e.g. 'summary.txt'
        content: Text content to save
    Returns:
        Confirmation with the absolute file path
    """
    notes_dir = Path(__file__).parent / "tmp" / "mcp_notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in filename if c.isalnum() or c in "._- ") or "note.txt"
    fp = notes_dir / safe
    fp.write_text(content, encoding="utf-8")
    return f"Saved {len(content)} chars to {fp}"


# ── Tool 4: Read Note ─────────────────────────────────────────────────────────
@mcp.tool()
def read_note(filename: str) -> str:
    """Read a previously saved note file.

    Args:
        filename: The filename to read (use list_notes to see what's available)
    Returns:
        File content as a string
    """
    notes_dir = Path(__file__).parent / "tmp" / "mcp_notes"
    fp = notes_dir / filename
    if not fp.exists():
        avail = [f.name for f in notes_dir.glob("*")] if notes_dir.exists() else []
        return f"'{filename}' not found. Available files: {avail}"
    return fp.read_text(encoding="utf-8")


# ── Tool 5: List Notes ────────────────────────────────────────────────────────
@mcp.tool()
def list_notes() -> str:
    """List all saved note files with their sizes.

    Returns:
        JSON array of objects with filename and size_bytes
    """
    notes_dir = Path(__file__).parent / "tmp" / "mcp_notes"
    if not notes_dir.exists():
        return json.dumps([])
    notes = [
        {"filename": f.name, "size_bytes": f.stat().st_size}
        for f in sorted(notes_dir.glob("*"))
        if f.is_file()
    ]
    return json.dumps(notes, indent=2)


# ── Tool 6: Calculator ────────────────────────────────────────────────────────
@mcp.tool()
def calculate(expression: str) -> str:
    """Evaluate a safe mathematical expression.

    Args:
        expression: e.g. '2 + 3 * 4', 'sqrt(144)', 'pi * 5**2'
    Returns:
        The result as a string
    """
    safe = {k: v for k, v in math.__dict__.items() if not k.startswith("_")}
    safe.update({"abs": abs, "round": round})
    try:
        result = eval(expression, {"__builtins__": {}}, safe)
        return f"{expression} = {result}"
    except Exception as exc:
        return f"Error evaluating '{expression}': {exc}"


if __name__ == "__main__":
    mcp.run(transport="stdio")