# blood-search

A complete web search stack in one zero-dependency Blood binary: a CLI, a SearXNG-compatible HTTP
daemon and an MCP server, all over free public APIs that need no keys.

```
blood-search "raft consensus"                 # Markdown, up to 15 distinct sites
blood-search fetch https://example.com --max-chars=4000  # one page as Markdown
blood-search fetch https://curl.se/docs/curl.1.html --find=--proto  # jump to keyword context
blood-search serve --bind 127.0.0.1:8888      # SearXNG JSON on localhost
blood-search mcp                              # MCP server on stdio
```

* **Tiny and idle.** One single native binary, ~6-7 MB RSS while serving, 0% CPU when nothing asks
  it a question. No Python, no Docker, no Redis, no SearXNG install.
* **SearXNG JSON drop-in.** `GET /search?format=json&q=...&categories=...&limit=...&compact=1`
  answers the shape clients already parse, so anything pointed at a SearXNG instance works.
* **MCP server.** Five tools over JSON-RPC 2.0 on stdio: `search_web`, `search_papers`,
  `search_blogs`, `search_code`, `fetch_smart`.
* **21 free, key-less sources plus Exa MCP.** Wikipedia, Wikidata, DuckDuckGo Instant Answer,
  Hacker News (Algolia), Lobsters, StackOverflow, Unix & Linux SE, GitHub repositories, GitHub
  issues/PRs, MDN, ArchWiki, man.archlinux.org, docs.rs, crates.io, npm, Marginalia, OpenAlex,
  arXiv, Crossref, EuropePMC and Hugging Face Papers — routed per category and asked in parallel.
  Exa MCP (`https://mcp.exa.ai/mcp`) is enabled by default via Exa's public free MCP endpoint.
  Every engine has a per-engine circuit breaker stored in the cache directory: a failure opens a
  suspension with exponential backoff (strike 1 -> 20 s, strike 2 -> 60 s, strike 3+ -> 180 s; an
  explicit Exa rate-limit starts at 60 s), the engine is skipped before `fan_out` and reported in
  `unresponsive_engines`, and a healthy reply clears its breaker. Optional `EXA_API_KEY` or
  `BLOOD_SEARCH_EXA_KEY` raises limits (never logged, never placed in the URL or curl argv: it is
  sent via a private 0600 curl `-K` config file); set `BLOOD_SEARCH_EXA=0` to disable Exa
  completely, and its cache key is separated from the Exa-enabled variant so stale Exa answers are
  never reused.
* **Exact result caps.** Markdown output returns at most 15 hits; JSON (`--json`, `--compact` or
  `/search?format=json`) accepts `limit` 1-40 (default 20).
* **Real dedup, not a list of ten GitHub links.** URLs are canonicalized (scheme, `www.` normalized
  in dedup keys, tracking parameters, trailing slash), merged across engines with a convergence
  boost, then capped at three results per host so a page of 20 spans many sites.
* **Weighted RRF (k = 20) + BM25F ranking, so filler cannot win.** Each engine's rank contributes
  `(engine_weight * 1000) / (20 + pos)` (Cormack SIGIR 2009 / SearXNG BM25F plugin), so a page
  several engines agree on naturally sums their RRF contributions without a magic convergence
  constant. Field relevance is BM25F-style — title 2.0x, content 1.0x, URL 0.5x — with
  term-frequency saturation and length normalization, plus a Marginalia worst-term coverage
  penalty: multi-term queries strongly reward matching all/most distinct terms and penalise
  missing the longest anchor term. A row sharing *no* token with the query is demoted by 400
  points. Popularity (stars, citations, votes, points, downloads, upvotes) adds a capped
  logarithmic boost scaled alongside RRF, accepted answers add +80, canonical docs hosts add +120,
  exact man-page stems (`curl(1)`, `bwrap(1)`, `git-worktree(1)`) add +160 and exact docs.rs crate
  stems (`tokio`) add +120. MDN is intent-routed in `it`: it joins web questions but never
  Rust/CLI ones.
* **Query-biased sentence snippets.** A Marginalia-style `SentenceSnippetExtractor` strips GitHub
  issue-template boilerplate (pre-submission checklists, checkboxes, `[!NOTE]`, `## Summary`),
  scores sentences by distinct query-token hits (length-weighted) plus contiguous multi-term and
  early-sentence bonuses, penalises URL/table/checkbox lines, and renders the top 1-2 non-duplicate
  sentences in original order joined with ` // `, clipped safely to 240 (or 120 compact) bytes.
  Both Markdown and wire JSON show the sentence that answers the query.
* **Native `site:` and quoted-phrase operators.** `site:docs.turso.tech` filters hits to that host
  (or its subdomains) and path prefix, passes `site:<host>[/<path>]` inside Exa's search query,
  strips `site:` from keyless APIs, and relaxes gracefully with a `site:... relaxed (0 strict
  matches)` note when nothing matches. `site:github.com/searxng/searxng` also sends GitHub's native
  `repo:searxng/searxng` qualifier. `"quoted phrases"` have their outer quotes stripped for APIs
  and earn a strong +400 boost when they match a title or snippet verbatim.
* **SSRF-safe `fetch_smart`, with keyword jump.** One public page as Markdown with `curl` plus
  optional `pdftotext`. `--find=TERM` (MCP `find`) searches the full page case-insensitively and
  returns up to three context windows, so a 260 KB man page answers `--proto` immediately. Firecrawl
  is **100% optional and not a dependency**: it is only tried when you set
  `BLOOD_SEARCH_FIRECRAWL_URL`. Loopback, RFC1918, link-local, CGNAT, benchmarking, documentation
  TEST-NET and reserved IPv4 ranges plus IPv6 literals are refused before any socket is opened, and
  DNS is resolved and checked before either Firecrawl or curl runs.

## Prerequisites

* [Blood toolchain](https://github.com/anomalyco/blood) (`blood`) to build from source. `package.blood`
  has **zero dependencies**.
* `curl` — **required** for `search` and `fetch`.
* `getent` — **required on Linux** for `fetch` DNS/SSRF checks.
* `pdftotext` from `poppler-utils` — optional, only needed to extract text from PDFs in `fetch`.
* Firecrawl — **not a dependency and never required**; optional only when you set
  `BLOOD_SEARCH_FIRECRAWL_URL`.
* Exa MCP — enabled by default over Exa's public free MCP (`https://mcp.exa.ai/mcp`); no key is
  required. `EXA_API_KEY` / `BLOOD_SEARCH_EXA_KEY` are optional for higher limits (sent only in a
  0600 curl config file, never in the URL or argv), and `BLOOD_SEARCH_EXA=0` disables the Exa
  upstream entirely.
* Python 3 — only for `bench/bench.py`; the binary itself has no Python runtime dependency.

## Quickstart

Build (Blood toolchain, no package dependencies):

```sh
blood build -o blood-search
```

Search from the shell:

```sh
./blood-search "postgres index bloat"              # Markdown, human or agent reading
./blood-search --json "raft consensus" --limit 20  # lean SearXNG-compatible JSON
./blood-search --compact --cat=it "borrow checker" # 120-char snippets, IT sources
./blood-search --cat=science "sparse attention"    # OpenAlex + arXiv + Crossref + EuropePMC
./blood-search --cat=blogs "rust async runtime"    # Hacker News + Lobsters + Marginalia
./blood-search --cat=facts "Raft consensus"        # Wikipedia + Wikidata
./blood-search 'site:github.com/searxng/searxng "rate limit"'  # site: + quoted phrase operators
./blood-search fetch https://example.com/doc --max-chars=4000  # one public page as Markdown
./blood-search fetch https://example.com/manpage --find=--proto  # keyword context windows
```

Run the daemon and check it:

```sh
./blood-search serve --bind 127.0.0.1:8888
curl -s localhost:8888/healthz
curl -s "localhost:8888/search?format=json&q=raft&categories=it&limit=5" | head -c 400
```

Optionally point Firecrawl at it — Firecrawl is **not a dependency**; `SEARXNG_ENDPOINT` only
replaces a Python SearXNG container if you already run Firecrawl. Firecrawl's full stack runs from
its own compose/env setup (it needs more than a bare `docker run`); set its SearXNG endpoint to
`http://host.docker.internal:8888` and bind the Docker bridge gateway alongside loopback so the
container can reach the daemon:

```sh
# Bind loopback plus the Docker bridge gateway (use your bridge IP, e.g. 172.17.0.1 or 172.18.0.1).
./blood-search serve --bind 127.0.0.1:8888,172.17.0.1:8888
# In Firecrawl's compose/env:
#   SEARXNG_ENDPOINT=http://host.docker.internal:8888
```

On Linux, add `--add-host=host.docker.internal:host-gateway` to the Firecrawl container (or its
compose `extra_hosts`) so `host.docker.internal` resolves to the host. `serve` accepts that Host
header (case-insensitive, optional port) while still rejecting lookalikes such as
`host.docker.internal.evil.com`.

`--bind` accepts a comma-separated list of **loopback or private RFC1918** addresses. `0.0.0.0`,
public IPs, host names and IPv6 literals are refused: this is a local service, not an
internet-exposed one.

Register the MCP server with any MCP client. The config is the standard `mcpServers` shape:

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

## Measured benchmark (2026-12-28)

8 queries, `limit=20`, same host, same network, medians per query. SearXNG is the stock Docker
image with its default engine set. Reproduce it with `bench/bench.py` (see below).

| Case | p50 | Bytes/query | Hits | Unique hosts | Bytes/hit | Valid | RSS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Blood search (general, cold) | 2245 ms | 6.0 KB/q | 20 hits | 10.8 unique hosts | 308 B/hit | 100% valid | 6.9 MB RAM |
| Blood search (general, RAM cached) | 0.2 ms | 6.0 KB/q | 20 hits | 10.8 unique hosts | 308 B/hit | 100% valid | 6.9 MB RAM |
| Blood search (it, compact=1, cold) | 1764 ms | 5.3 KB/q | 20 hits | 10.8 unique hosts | 271 B/hit | 100% valid | 6.9 MB RAM |
| Default SearXNG (Docker, cold) | 286 ms | 17.4 KB/q | 20 hits | 17.9 unique hosts | 889 B/hit | 100% valid | 97.8 MB RAM |
| Default SearXNG (Docker, repeat) | 283 ms | 17.3 KB/q | 20 hits | 18.4 unique hosts | 888 B/hit | 100% valid | 97.8 MB RAM |
| OpenCode `websearch` (LLM + Exa) | 4851 ms | 1.5 KB/q | 4.5 hits | 3.8 unique hosts | 333 B/hit | not measured | cloud (n/a) |

The OpenCode row is a head-to-head run of the same query set through OpenCode's `websearch` tool
rather than `bench/bench.py`: it is LLM-planned and Exa-backed, so it is not a cold HTTP fan-out and
the script cannot reproduce it. Everything else in the table is `bench/bench.py`.

The table was measured before Exa MCP became default-on. With Exa enabled, a cold query also fans
out to `https://mcp.exa.ai/mcp` inside the same parallel wave (1.8 s budget), so it cannot add its
latency serially; when Exa is rate-limited it is skipped for 60 s and the 21 keyless sources answer
alone.

Read that honestly, in both directions:

* **SearXNG wins the cold open-web request.** 286 ms against 2245 ms, and more domains per query
  (17.9 hosts against 10.8) because it queries far more general engines and does not cap per host.
  If you need the broadest cold crawl of the open web, a full SearXNG is still the better tool.
* **After the cold request, `blood-search` wins on speed, RAM and payload size.** 14x less RAM
  (6.9 MB against 97.8 MB), ~2.9x smaller payloads (17.4 KB vs 6.0 KB; 3.3x with `--compact`,
  17.4 KB vs 5.3 KB), and a repeat of the same question is 1400x faster (0.2 ms against 283 ms)
  because it is answered straight out of a 128-entry RAM tier — no engine is contacted at all.
  SearXNG still returns more unique hosts per cold query (17.9 against 10.8) because it queries
  more engines and does not cap per host, so it remains the broader crawl; `blood-search` trades
  that breadth for a lean, cached, low-memory service.
* **Against OpenCode, the win is speed, volume and cost; the loss is neural recall.** 2x faster cold
  (2245 ms against 4851 ms), 24,000x faster on a repeat (0.2 ms against 4851 ms), 4x more hits (20
  against 4.5), ~2.8x more distinct sites (10.8 against 3.8), $0 in API spend and 6.9 MB of RAM instead
  of a cloud round-trip. Honestly: an LLM-planned, Exa-backed search still surfaces curated blog
  landing pages that pure token overlap cannot find, so 4.5 hand-picked hits can read better than 20
  keyword matches on a fuzzy question. What the query-term rerank above does buy is the other half —
  no more `Django/Deployment` for `sqlite fts5 bm25`, and no more `Array.prototype.map` for
  `bitemporal knowledge graph`, which is what made the top-4 unusable before.

The latency gap is the deliberate trade: the fast categories hold every engine to a 2.5 s budget,
science holds its upstreams to 2.0 s (Crossref 1.4 s), Marginalia to 2.0 s, and each category asks
fewer, higher-signal sources — which is what keeps the binary small, the payload lean and the second
request free.

Reproduce:

```sh
python3 bench/bench.py --binary ./blood-search
python3 bench/bench.py --binary ./blood-search --searxng http://127.0.0.1:18889
```

The script starts its own `blood-search serve` on a loopback port, measures cold `general`,
RAM-cached `general` and cold `it, compact=1` cases, optionally measures a SearXNG instance you
point it at (matching its Docker container by the published host port of `--searxng`), and prints
the same Markdown table with every row labelled by its actual category.

## Categories

| `--cat` | Sources |
| --- | --- |
| `general` (default) | Wikipedia, DuckDuckGo Instant Answer, Hacker News, Lobsters, StackOverflow, GitHub repositories, GitHub issues/PRs (no arXiv); man.archlinux.org for CLI/Linux/systems queries; Exa MCP when enabled and not in cooldown |
| `it` | GitHub repositories, GitHub issues/PRs, StackOverflow, Unix & Linux SE, ArchWiki, man.archlinux.org; MDN and npm for web/JS queries; docs.rs and crates.io for Rust queries; Exa MCP when enabled and not in cooldown |
| `science` | OpenAlex, arXiv, Crossref, EuropePMC, Hugging Face Papers (2.0 s budget, Crossref 1.4 s, HF Papers 1.8 s) |
| `blogs` | Hacker News, Lobsters, Marginalia; Exa MCP when enabled and not in cooldown (HN/Lobsters 2.5 s, Marginalia 2.0 s, Exa 1.8 s budget) |
| `facts` | Wikipedia, Wikidata |

## Security defaults and environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `BLOOD_SEARCH_CACHE_DIR` | `~/.cache/blood-search` | Disk cache directory (10-minute TTL, 256 files max; also holds per-engine `bs-breaker-<engine>` circuit-breaker state) |
| `BLOOD_SEARCH_NO_CACHE` | unset | `1` disables the disk cache and circuit-breaker suppression: network only |
| `BLOOD_SEARCH_EXA` | `1` (enabled) | Exa MCP upstream; `0` or `false` disables it completely |
| `BLOOD_SEARCH_EXA_KEY` | empty | Optional Exa API key (takes precedence over `EXA_API_KEY`; never logged, never in the URL/argv) |
| `EXA_API_KEY` | empty | Optional Exa API key for higher limits on `https://mcp.exa.ai/mcp` (sent via a 0600 curl config) |
| `BLOOD_SEARCH_FIRECRAWL_URL` | empty (disabled) | Optional Firecrawl base URL for `fetch_smart`; Firecrawl is not a dependency and is only contacted when you set this |
| `BLOOD_SEARCH_USER_AGENT` | `blood-search/0.1 (+https://github.com/lkukec22/blood-search)` | User-Agent every upstream sees |
| `BLOOD_SEARCH_SERVE_WORKERS` | `8` | Worker threads for `serve` (max 32) |
| `TMPDIR` | `/tmp` | Scratch directory for `fetch_smart` downloads (removed after each fetch) |

Defaults worth knowing:

* `serve` binds loopback or private RFC1918 addresses only and refuses `0.0.0.0`, public IPs, host
  names and IPv6 literals.
* `fetch_smart` refuses non-`http(s)` schemes, `localhost`, `*.local`, `*.internal`, IPv6
  literals, credentials in the URL, and every private, loopback, link-local, CGNAT, benchmarking,
  documentation TEST-NET, multicast and reserved IPv4 range.
* Upstream requests are bounded: gzip accepted, 1.5 s connect, 2.5 s total for fast engines,
  science 2.0 s (Crossref 1.4 s), Marginalia 2.0 s, Exa 1.8 s. A dead source is simply absent from
  the answer.
* Every engine runs behind a per-engine circuit breaker (`bs-breaker-<engine>` in the cache
  directory): failures open exponential backoff windows of 20 s, 60 s and 180 s (an explicit Exa
  rate-limit starts at 60 s), open engines are skipped before `fan_out` and reported in
  `unresponsive_engines`, and a success clears the breaker. Exa MCP is enabled by default
  (`https://mcp.exa.ai/mcp`) and runs in the same parallel fan-out; a rate-limit/error reply marks
  Exa unresponsive and is never leaked as a result, and the search falls back to the keyless
  sources. A valid hit whose snippet merely mentions "rate limit" is still parsed normally. Exa
  settings are resolved once at `serve` startup and passed down, so `BLOOD_SEARCH_EXA=0` works on
  every OS and the cache key separates Exa-enabled and Exa-disabled answers. With
  `BLOOD_SEARCH_NO_CACHE=1` breaker state is ignored for deterministic cold runs.
* Failed, empty or heavily degraded (at least half the upstreams down) results are never cached on
  disk or in RAM, and Markdown output notes any unavailable engines (for example
  `- note: unavailable: stackoverflow, exa`) instead of silently omitting them.
* man.archlinux.org results keep English `.en` (or language-neutral) pages and skip localized
  translations like `.ar` or `.de`.
* No keys or accounts are required and there is no telemetry. Outbound traffic is the public search
  APIs above, Exa's public MCP endpoint unless `BLOOD_SEARCH_EXA=0`, plus your own Firecrawl
  instance only if you explicitly opt in with `BLOOD_SEARCH_FIRECRAWL_URL`.

## Package layout

```
package.blood         name blood_search, version 0.1.0, entry blood_search.main
src/main.blood        CLI: search, fetch, serve, mcp, --help, --version
src/util.blood        lowercase, env, clock, hex, UTF-8 truncation, URL normalization, JSON helpers
src/cache.blood       disk TTL cache, 128-entry in-memory tier and per-engine circuit breaker
src/fetch.blood       curl, the SSRF guard, upstream parsers, fetch_smart, best_snippet
src/sources.blood     source routing, RRF+BM25F ranking, site:/quote operators, dedup, diversity
src/serve.blood       HTTP/1.1 server, worker threads, shared RAM cache
src/rpc.blood         JSON-RPC 2.0 framing, MCP tool schemas and dispatch
src/*_tests.blood     test suite (run with `blood test`)
bench/bench.py        reproducible benchmark against SearXNG
```

## Development

```sh
blood check                     # types and effect wiring
blood test                      # test suite
bandage                         # dead code, duplication, complexity
blood build -o blood-search
```

## License

MIT, 2026 Luka Kukec. See [LICENSE](LICENSE).
