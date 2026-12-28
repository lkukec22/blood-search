#!/usr/bin/env python3
"""Reproducible benchmark: blood-search serve vs any SearXNG-compatible instance.

Starts `blood-search serve` on a loopback port, then measures five cases over the same query
set and prints one Markdown table:

  * blood-search, general, cold          (category general, no cache, one fan-out per query)
  * blood-search, general, RAM cached    (category general, same queries from the hot tier)
  * blood-search, it, compact=1, cold    (category it, 120-char snippets, no cache)
  * SearXNG, cold                        (--searxng only)
  * SearXNG, repeat                      (--searxng only)

Every metric is a median over the query set, so one slow upstream cannot move the number:
p50 latency, response bytes per query, results per query, unique hosts per query, bytes per
hit, the share of responses that are parseable JSON full of absolute http(s) URLs, and the
resident set size of the answering process.

Usage:
    python3 bench/bench.py --binary ./blood-search
    python3 bench/bench.py --binary ./blood-search --searxng http://127.0.0.1:18889
    python3 bench/bench.py --binary ./blood-search --queries 12 --port 18899

Only the Python standard library is used, and nothing is written outside a temporary directory.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

QUERIES = [
    "raft consensus algorithm",
    "postgres index bloat",
    "python asyncio cancellation",
    "llm context window limits",
    "rust borrow checker explained",
    "linux tcp congestion control",
    "vector database benchmarks",
    "http cache control headers",
]

BLOOD_LIMIT = 20
SEARXNG_LIMIT = 20
STARTUP_TIMEOUT_S = 20.0
REQUEST_TIMEOUT_S = 60.0


def get(url, timeout=REQUEST_TIMEOUT_S, quiet=False):
    """One GET: (body bytes, elapsed seconds). Raises nothing on HTTP errors."""
    started = time.perf_counter()
    request = urllib.request.Request(url, headers={"User-Agent": "blood-search-bench/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as error:
        body = b""
        if not quiet:
            print("  request failed: {0}".format(error), file=sys.stderr)
    return body, time.perf_counter() - started


def rss_mb(pid):
    """Resident set size of one process in MB, or 0.0 when it cannot be read."""
    try:
        with open("/proc/{0}/status".format(pid), "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return float(line.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


def find_binary(explicit):
    """An explicit path, else the usual build outputs, else whatever is on PATH."""
    if explicit:
        return explicit
    for candidate in ("./blood-search", "./blood_search", "./target/release/blood-search"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which("blood-search") or shutil.which("blood_search")
    if not found:
        sys.exit("bench: no blood-search binary found (pass --binary PATH)")
    return found


class Server:
    """A `blood-search serve` process on one loopback port."""

    def __init__(self, binary, port, no_cache, workdir):
        env = dict(os.environ)
        env["BLOOD_SEARCH_CACHE_DIR"] = os.path.join(workdir, "cache-{0}".format(port))
        if no_cache:
            env["BLOOD_SEARCH_NO_CACHE"] = "1"
        else:
            env.pop("BLOOD_SEARCH_NO_CACHE", None)
        self.url = "http://127.0.0.1:{0}".format(port)
        self.process = subprocess.Popen(
            [binary, "serve", "--bind", "127.0.0.1:{0}".format(port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def wait_ready(self):
        deadline = time.time() + STARTUP_TIMEOUT_S
        while time.time() < deadline:
            if self.process.poll() is not None:
                sys.exit("bench: blood-search serve exited during startup")
            body, _ = get("{0}/healthz".format(self.url), timeout=2.0, quiet=True)
            if body.strip() == b"ok":
                return
            time.sleep(0.1)
        sys.exit("bench: blood-search serve did not answer /healthz")

    def rss_mb(self):
        return rss_mb(self.process.pid)

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()


def blood_url(base, query, category, limit, compact):
    params = [("format", "json"), ("q", query), ("categories", category), ("limit", str(limit))]
    if compact:
        params.append(("compact", "1"))
    return "{0}/search?{1}".format(base, urllib.parse.urlencode(params))


def searxng_url(base, query, limit):
    params = [("format", "json"), ("q", query), ("limit", str(limit))]
    return "{0}/search?{1}".format(base.rstrip("/"), urllib.parse.urlencode(params))


def hosts_of(results):
    """Unique hostnames in one result list, lowercased and without `www.`."""
    hosts = set()
    for item in results:
        url = item.get("url") or ""
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            hosts.add(host)
    return hosts


def is_valid(body):
    """True when the response is JSON with a results array of absolute http(s) URLs."""
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
    except (ValueError, AttributeError):
        return False
    results = payload.get("results")
    if not isinstance(results, list):
        return False
    for item in results:
        url = (item or {}).get("url") or ""
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("http", "https") or "." not in (parsed.hostname or ""):
            return False
    return True


def results_of(body):
    """The `results` array of one response, empty when the body is not JSON."""
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return []
    results = payload.get("results")
    return results if isinstance(results, list) else []


def measure(name, urls, rss):
    """Fetch every URL once and summarize the case as medians."""
    latencies = []
    sizes = []
    hit_counts = []
    host_counts = []
    per_hit = []
    valid = 0
    for url in urls:
        body, elapsed = get(url)
        latencies.append(elapsed * 1000.0)
        sizes.append(len(body))
        if is_valid(body):
            valid += 1
        results = results_of(body)
        hits = len(results)
        hit_counts.append(hits)
        host_counts.append(len(hosts_of(results)))
        per_hit.append(len(body) / hits if hits else 0.0)
    return {
        "name": name,
        "p50_ms": statistics.median(latencies),
        "kb": statistics.median(sizes) / 1024.0,
        "hits": statistics.median(hit_counts),
        "hosts": statistics.median(host_counts),
        "bytes_per_hit": statistics.median(per_hit),
        "valid_pct": 100.0 * valid / len(urls),
        "rss_mb": rss(),
    }


def render(rows):
    """The Markdown table, one row per case."""
    lines = [
        "| Case | p50 | Bytes/query | Hits | Unique hosts | Bytes/hit | Valid | RSS |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        rss_text = "-" if row["rss_mb"] is None else "{0:.1f} MB RAM".format(row["rss_mb"])
        lines.append(
            "| {name} | {p50:.0f} ms | {kb:.1f} KB/q | {hits:.0f} hits | {hosts:.1f} unique hosts "
            "| {bph:.0f} B/hit | {valid:.0f}% valid | {rss} |".format(
                name=row["name"],
                p50=row["p50_ms"],
                kb=row["kb"],
                hits=row["hits"],
                hosts=row["hosts"],
                bph=row["bytes_per_hit"],
                valid=row["valid_pct"],
                rss=rss_text,
            )
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Benchmark blood-search serve against SearXNG.")
    parser.add_argument("--binary", help="path to the blood-search binary")
    parser.add_argument("--searxng", help="SearXNG base URL, e.g. http://127.0.0.1:18889")
    parser.add_argument("--queries", type=int, default=len(QUERIES), help="queries to measure")
    parser.add_argument("--port", type=int, default=18888, help="loopback port for blood-search")
    parser.add_argument("--limit", type=int, default=BLOOD_LIMIT, help="results per query")
    args = parser.parse_args()

    binary = find_binary(args.binary)
    queries = QUERIES[: max(1, min(args.queries, len(QUERIES)))]
    workdir = tempfile.mkdtemp(prefix="blood-bench-")
    rows = []
    cold = None
    hot = None
    try:
        cold = Server(binary, args.port, True, workdir)
        cold.wait_ready()
        hot = Server(binary, args.port + 1, False, workdir)
        hot.wait_ready()
        print("bench: {0} queries, limit {1}".format(len(queries), args.limit), file=sys.stderr)

        general = [blood_url(cold.url, query, "general", args.limit, False) for query in queries]
        rows.append(measure("Blood search (general, cold)", general, cold.rss_mb))

        warm = [blood_url(hot.url, query, "general", args.limit, False) for query in queries]
        for url in warm:  # prime the RAM tier, then measure the same questions again
            get(url)
        rows.append(measure("Blood search (general, RAM cached)", warm, hot.rss_mb))

        compact = [blood_url(cold.url, query, "it", args.limit, True) for query in queries]
        rows.append(measure("Blood search (it, compact=1, cold)", compact, cold.rss_mb))

        if args.searxng:
            cold_urls = [searxng_url(args.searxng, query, SEARXNG_LIMIT) for query in queries]
            docker_rss = lambda: searxng_rss(args.searxng)
            rows.append(measure("Default SearXNG (Docker, cold)", cold_urls, docker_rss))
            rows.append(measure("Default SearXNG (Docker, repeat)", cold_urls, docker_rss))
        else:
            print("bench: no --searxng given, so the two SearXNG rows are omitted", file=sys.stderr)
    finally:
        if hot is not None:
            hot.stop()
        if cold is not None:
            cold.stop()
        shutil.rmtree(workdir, ignore_errors=True)

    print(render(rows))


def searxng_port(base):
    """The published host port of a SearXNG base URL, defaulting by scheme."""
    parsed = urllib.parse.urlsplit(base if "://" in base else "http://" + base)
    if parsed.port is not None:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def searxng_rss(base):
    """RSS of the SearXNG container publishing `base`'s port, or None when Docker cannot tell."""
    if shutil.which("docker") is None:
        return None
    port = searxng_port(base)
    try:
        out = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}\t{{.Ports}}"],
            capture_output=True, text=True, timeout=10, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    needle = ":{0}->".format(port)
    name = None
    for line in out.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        candidate, ports = parts[0].strip(), parts[1]
        if needle in ports:
            name = candidate
            break
    if name is None:
        return None
    try:
        stats = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name],
            capture_output=True, text=True, timeout=20, check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not stats:
        return None
    return parse_mem_mb(stats.split("/")[0].strip())


def parse_mem_mb(size):
    """Parse a docker `MemUsage` component (KiB/MiB/GiB or KB/MB/GB) into MiB."""
    number = "".join(ch for ch in size if ch.isdigit() or ch == ".")
    try:
        value = float(number)
    except ValueError:
        return None
    unit = size.strip().upper()
    if unit.endswith("KIB") or unit.endswith("KB"):
        value /= 1024.0
    elif unit.endswith("GIB") or unit.endswith("GB"):
        value *= 1024.0
    return value


if __name__ == "__main__":
    main()
