<p align="center">
  <img src="assets/icon.png" alt="blood-search icon" width="112" />
</p>

<h1 align="center">blood-search</h1>

<p align="center">
  Fast, zero-key web search for developers and AI agents in one native <a href="https://github.com/anomalyco/blood">Blood</a> binary.
</p>

Use it as a **CLI**, a **SearXNG-compatible HTTP server**, or an **MCP server** over 28 free public sources plus Exa's free MCP endpoint. No Python, no Docker, no API keys required.

```sh
blood-search "raft consensus"
blood-search 'site:github.com/searxng/searxng "results" -django'
blood-search fetch https://man.archlinux.org/man/core/curl/curl.1.en --find=--proto
blood-search serve --bind 127.0.0.1:8888
blood-search mcp
```

## Why blood-search?

- **Tiny & fast:** One native binary (~4-7 MB RAM while serving, 0% idle CPU, 0.2 ms RAM-cached repeats).
- **Built for AI agents:** Compact Markdown & JSON snippets (2-6 KB instead of 17-100 KB dumps), native `site:`, `"quoted phrase"` and `-exclude` operators, and `fetch --find` to jump straight to matching sections inside huge docs or PDFs.
- **28 keyless sources + Exa MCP:** Searches 28 free APIs in parallel (GitHub, StackOverflow, HN and HN comments, Lobsters, Wikipedia, OpenAlex, arXiv, HAL, Internet Archive texts/PDFs, DuckDuckGo Lite, PyPI, Mwmbl, LessWrong, `man.archlinux.org`, `docs.rs`, MDN, etc.) alongside Exa's free public MCP (`https://mcp.exa.ai/mcp`). Every source runs behind a 3-strike half-open circuit breaker so rate-limited or dead upstreams never stall your search.
- **Rare-context escape hatch:** `--cat=rare` (or the `search_rare` MCP tool) fans out over Internet Archive texts, HN comments, HAL theses, Mwmbl small web, LessWrong and Marginalia to escape mid-tail AI slop.
- **Clean ranking & dedup:** Weighted RRF (`k = 20`) + BM25F scoring, English suffix stemming, freshness bonus on tech/AI queries, popularity/official-docs boosts, query-biased sentence snippets, URL canonicalization, near-duplicate clustering (trigram Jaccard), and a 3-per-host cap. SEO-slop and unreliable hosts (content farms, ResearchGate, Academia.edu, Scribd) are downranked.
- **Two-stage hydration:** Top-K results get their snippets upgraded from the live page (disable with `--no-hydrate` or `BLOOD_SEARCH_NO_HYDRATE=1`).
- **Dead links recovered:** `fetch` and `fetch_smart` automatically fall back to the Wayback Machine on 404, 410 or empty bodies.
- **Safe by default:** `serve` binds loopback or private RFC1918 only; `fetch` blocks private/loopback/reserved IPs (with DNS pinning, redirect checks, and `curl --globoff`).

## Quickstart

**Requirements:** `curl` (required), `getent` (Linux) or `dscacheutil` (macOS, built-in) for `fetch` DNS checks, and optional `pdftotext` (`poppler-utils`) for PDFs.

**Download prebuilt binary:**

```sh
# macOS (Apple Silicon)
curl -fsSL "https://github.com/lkukec22/blood-search/releases/latest/download/blood-search-macos-arm64" -o ~/.local/bin/blood-search
chmod +x ~/.local/bin/blood-search

# Linux (x86_64 or aarch64)
curl -fsSL "https://github.com/lkukec22/blood-search/releases/latest/download/blood-search-linux-$(uname -m)" -o ~/.local/bin/blood-search
chmod +x ~/.local/bin/blood-search
```

Or build from source with the [Blood toolchain](https://github.com/anomalyco/blood) (zero package dependencies):

```sh
blood build -o blood-search
```

```sh
# Search (Markdown by default, or --json / --compact)
blood-search "postgres advisory locks"
blood-search --cat=it "rust tokio select"
blood-search --cat=science "flashattention"
blood-search --cat=blogs "lmax disruptor"
blood-search --cat=rare "gwern spaced repetition"
blood-search --no-hydrate --json --limit=20 "sqlite fts5"

# Fetch one page as clean Markdown (or jump straight to a term)
blood-search fetch https://example.com/docs --max-chars=4000
blood-search fetch https://man.archlinux.org/man/core/curl/curl.1.en --find=--proto
```

### Run as an MCP server

Add to Claude Code, OpenCode, Cursor, or any MCP client:

```json
{
  "mcpServers": {
    "blood_search": {
      "command": "/path/to/blood-search",
      "args": ["mcp"]
    }
  }
}
```

Exposes 6 tools over stdio JSON-RPC 2.0: `search_web`, `search_papers`, `search_blogs`, `search_code`, `search_rare`, and `fetch_smart` (with `offset` and `find`). Identical in-flight requests coalesce through a running `serve` daemon when one is reachable (`BLOOD_SEARCH_DAEMON_URL`).

### Run as a SearXNG drop-in daemon

```sh
./blood-search serve --bind 127.0.0.1:8888
curl -s "http://127.0.0.1:8888/search?format=json&q=raft&categories=it&limit=10"
```

Using Docker (e.g. local Firecrawl)? Bind your Docker bridge IP alongside loopback (`--bind 127.0.0.1:8888,172.17.0.1:8888`), add `--add-host=host.docker.internal:host-gateway` on Linux, and set `SEARXNG_ENDPOINT=http://host.docker.internal:8888`. Firecrawl is completely optional and never required.

## Categories

| `--cat` | Sources |
| --- | --- |
| `general` *(default)* | Wikipedia, DDG Instant, DDG Lite, HN, Lobsters, StackOverflow, GitHub repos & issues, `man.archlinux.org` (CLI queries), Exa MCP |
| `it` | GitHub repos & issues, StackOverflow, Unix SE, ArchWiki, `man.archlinux.org`, PyPI (Python), MDN/npm (web), `docs.rs`/crates.io (Rust), Exa MCP |
| `science` | OpenAlex, arXiv, Crossref, EuropePMC, Hugging Face Papers, HAL |
| `blogs` | Hacker News, HN comments, Lobsters, Marginalia, Mwmbl, Exa MCP |
| `facts` | Wikipedia, Wikidata |
| `rare` | Internet Archive texts/PDFs, HN comments, HAL, Mwmbl, LessWrong, Marginalia |

## Honest tradeoffs & benchmarks

Measured on 8 queries (`limit=20`, reproduced with `python3 bench/bench.py --binary ./blood-search`):

| Engine | Cold p50 | Repeat p50 | Payload | Unique hosts | RAM |
| --- | --- | --- | --- | --- | --- |
| **blood-search** *(general)* | 2245 ms | **0.2 ms** | **6.0 KB** | 10.8 | **6.9 MB** |
| **blood-search** *(it, compact)* | 1764 ms | **0.2 ms** | **5.3 KB** | 10.8 | **6.9 MB** |
| **SearXNG** *(Docker default)* | **286 ms** | 283 ms | 17.4 KB | **17.9** | 97.8 MB |

Quality across 24 real queries is tracked with `python3 bench/eval_quality.py --bin ./blood-search` (host diversity, snippet rate, near-duplicate rate, primary-source ratio, latency).

- **When `blood-search` wins:** Tiny RAM (14x smaller than Docker SearXNG), 3x smaller agent payloads, instant 0.2 ms cached repeats, `fetch --find` for huge docs/PDFs, and zero-key developer/paper/code lookups.
- **When it doesn't:** A full SearXNG install crawls more cold open-web hosts; paid neural APIs (Exa/Brave) still win broad consumer or SaaS vendor-doc queries once Exa's free rate limit trips.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `BLOOD_SEARCH_EXA` | `1` | Set `0` to disable Exa MCP and use only the 28 keyless sources |
| `EXA_API_KEY` / `BLOOD_SEARCH_EXA_KEY` | unset | Optional Exa key for higher limits (sent via a private `0600` curl config, never in URL/argv) |
| `BLOOD_SEARCH_CACHE_DIR` | `~/.cache/blood-search` | Disk cache (10 min TTL, 256 files) & per-engine circuit-breaker state |
| `BLOOD_SEARCH_NO_CACHE` | unset | Set `1` to bypass all caches and breakers |
| `BLOOD_SEARCH_DAEMON_URL` | `http://127.0.0.1:8888` | Running `serve` daemon to proxy/coalesce through |
| `BLOOD_SEARCH_NO_DAEMON` | unset | Set `1` to never proxy search requests through a daemon |
| `BLOOD_SEARCH_NO_HYDRATE` | unset | Set `1` to disable two-stage top-K snippet hydration |
| `BLOOD_SEARCH_FIRECRAWL_URL` | unset | Optional local Firecrawl endpoint for `fetch_smart` |
| `BLOOD_SEARCH_SERVE_WORKERS` | `8` | HTTP worker threads (max `32`) |
| `BLOOD_SEARCH_USER_AGENT` | `blood-search/0.2 (...)` | Custom User-Agent header |
| `TMPDIR` | `/tmp` | Scratch directory for `fetch` |

## Development & License

```sh
blood check && blood test && blood lint && bandage && blood build -o blood-search
```

MIT License, 2026 Luka Kukec. See [LICENSE](LICENSE).
