#!/usr/bin/env python3
"""Search result quality evaluation across 24 diverse real queries.

Measures, for one blood-search binary:
  (a) mean result count
  (b) unique host diversity (mean distinct hosts per query, plus ratio)
  (c) non-empty snippet rate (>= 80 chars)
  (d) duplicate / near-duplicate rate (canonical URL equality or title trigram Jaccard >= 0.78)
  (e) unavailable-engine count (mean per query)
  (f) primary-source top-5 ratio
  (g) p50 / p95 latency

Usage:
    python3 bench/eval_quality.py --bin ./blood-search
    python3 bench/eval_quality.py --bin ~/.local/bin/blood-search --save before.json
Only the Python standard library is used.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.parse

LIMIT = 10

# Each query: (category, query, primary_host_substrings)
QUERIES = [
    # 6 general web / tech
    ("general", "raft consensus algorithm",
     ["arxiv.org", "raft.github.io", "github.com", "en.wikipedia.org", "doi.org", "research.google"]),
    ("general", "python asyncio task cancellation",
     ["docs.python.org", "github.com", "stackoverflow.com", "peps.python.org", "bugs.python.org"]),
    ("general", 'site:github.com/rust-lang/rust "async fn"',
     ["github.com"]),
    ("general", "sqlite fts5 bm25 ranking",
     ["sqlite.org", "github.com", "stackoverflow.com", "sqlite.org/fts5.html"]),
    ("general", "linux io_uring -windows",
     ["kernel.org", "man7.org", "github.com", "lwn.net", "man.archlinux.org", "docs.kernel.org"]),
    ("general", '"http 429" retry-after header',
     ["developer.mozilla.org", "rfc-editor.org", "httpwg.org", "ietf.org", "datatracker.ietf.org"]),
    # 6 code / debugging
    ("it", "rust tokio select biased cancellation",
     ["docs.rs", "tokio.rs", "github.com", "doc.rust-lang.org", "stackoverflow.com"]),
    ("it", "python asyncio -pytest",
     ["docs.python.org", "github.com", "stackoverflow.com", "peps.python.org"]),
    ("it", "postgres index bloat monitoring",
     ["postgresql.org", "github.com", "stackoverflow.com", "dba.stackexchange.com", "wiki.postgresql.org"]),
    ("it", "javascript fetch cors preflight",
     ["developer.mozilla.org", "github.com", "stackoverflow.com", "fetch.spec.whatwg.org", "w3.org"]),
    ("it", "bubblewrap unshare user namespace",
     ["github.com/containers", "man.archlinux.org", "man7.org", "github.com", "archlinux.org"]),
    ("it", "site:github.com/ggml-org/llama.cpp quantization",
     ["github.com"]),
    # 6 academic / AI papers
    ("science", '"retrieval augmented generation" evaluation',
     ["arxiv.org", "aclanthology.org", "doi.org", "openreview.net", "semanticscholar.org", "openalex.org"]),
    ("science", "flash attention io aware algorithm",
     ["arxiv.org", "doi.org", "openreview.net", "proceedings.neurips.cc", "openalex.org"]),
    ("science", '"mixture of experts" routing load balancing',
     ["arxiv.org", "doi.org", "openreview.net", "proceedings.mlr.press", "aclanthology.org"]),
    ("science", "diffusion models score matching",
     ["arxiv.org", "doi.org", "openreview.net", "proceedings.neurips.cc", "jmlr.org"]),
    ("science", '"raft consensus" formal verification',
     ["arxiv.org", "doi.org", "dl.acm.org", "usenix.org", "research.google", "openreview.net"]),
    ("science", 'site:arxiv.org "test-time compute" reasoning',
     ["arxiv.org"]),
    # 6 blogs / postmortems
    ("blogs", "postgres vacuum dead tuples postmortem",
     ["postgresql.org", "github.com", "lwn.net", "blog", "engineering", "medium.com", "cybertec-postgresql.com"]),
    ("blogs", '"cache stampede" production incident',
     ["github.com", "blog", "engineering", "cloudflare.com", "medium.com", "stripe.com", "shopify.engineering"]),
    ("blogs", "kubernetes control plane outage postmortem",
     ["github.com", "blog", "engineering", "cloud.google.com", "kubernetes.io", "medium.com", "postmortem"]),
    ("blogs", "sqlite write contention production",
     ["sqlite.org", "github.com", "blog", "lwn.net", "engineering", "medium.com", "fly.io", "turso.tech"]),
    ("blogs", "linux oom killer debugging",
     ["kernel.org", "lwn.net", "github.com", "blog", "stackoverflow.com", "man7.org", "engineering"]),
    ("blogs", "flaky tests ci debugging",
     ["github.com", "martinfowler.com", "blog", "engineering", "medium.com", "google.com", "slack.engineering"]),
]


def canon_url(raw):
    s = raw.strip()
    if not s:
        return ""
    p = urllib.parse.urlsplit(s)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    return "https://" + host + path


def host_of(raw):
    p = urllib.parse.urlsplit(raw.strip())
    h = (p.hostname or "").lower()
    if h.startswith("www."):
        h = h[4:]
    return h


def trigrams(text):
    s = " ".join((text or "").lower().split())
    if len(s) < 3:
        return {s} if s else set()
    return {s[i:i + 3] for i in range(len(s) - 2)}


def jaccard(a, b):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def is_near_dup(a, b):
    if a["url"] and a["url"] == b["url"]:
        return True
    ta, tb = trigrams(a.get("title", "")), trigrams(b.get("title", ""))
    if ta and tb and jaccard(ta, tb) >= 0.78:
        return True
    sa, sb = trigrams(a.get("content", "")), trigrams(b.get("content", ""))
    if len(a.get("content", "")) >= 40 and len(b.get("content", "")) >= 40 and jaccard(sa, sb) >= 0.78:
        return True
    return False


def run_one(binary, category, query, env):
    cmd = [binary, "--json", "--cat=" + category, "--limit=" + str(LIMIT), query]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=40, env=env)
        dt = time.perf_counter() - t0
        data = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout.strip() else {}
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as exc:
        dt = time.perf_counter() - t0
        data = {}
        print("  FAILED {0!r}: {1}".format(query, exc), file=sys.stderr)
    return data, dt


def evaluate(binary, env, verbose=False):
    results = []
    latencies = []
    total_results = 0
    total_unique_hosts = 0
    snippet_ok = 0
    dup_count = 0
    unavailable = 0
    top5_primary = 0
    top5_total = 0
    per_query = []

    for category, query, primary in QUERIES:
        data, dt = run_one(binary, category, query, env)
        latencies.append(dt)
        rows = data.get("results", []) if isinstance(data, dict) else []
        un = data.get("unresponsive_engines", []) if isinstance(data, dict) else []
        unavailable += len(un)
        total_results += len(rows)
        hosts = {host_of(r.get("url", "")) for r in rows if r.get("url")}
        total_unique_hosts += len(hosts)
        for r in rows:
            if len((r.get("content") or "").strip()) >= 80:
                snippet_ok += 1
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                if is_near_dup(rows[i], rows[j]):
                    dup_count += 1
                    break
        for r in rows[:5]:
            top5_total += 1
            h = host_of(r.get("url", ""))
            if any(p in h for p in primary):
                top5_primary += 1
        per_query.append({
            "category": category, "query": query, "results": len(rows),
            "unique_hosts": len(hosts), "unavailable": un, "seconds": round(dt, 3),
        })
        if verbose:
            print("{0:8s} {1:5.2f}s n={2:2d} hosts={3:2d} un={4} {5}".format(
                category, dt, len(rows), len(hosts), ",".join(un) or "-", query))

    latencies_sorted = sorted(latencies)
    def pct(p):
        if not latencies_sorted:
            return 0.0
        idx = min(len(latencies_sorted) - 1, int(round((p / 100.0) * (len(latencies_sorted) - 1))))
        return latencies_sorted[idx]

    metrics = {
        "queries": len(QUERIES),
        "mean_result_count": round(total_results / float(len(QUERIES)), 2),
        "mean_unique_hosts": round(total_unique_hosts / float(len(QUERIES)), 2),
        "unique_host_ratio": round(total_unique_hosts / float(total_results), 3) if total_results else 0.0,
        "snippet_nonempty_rate": round(snippet_ok / float(total_results), 3) if total_results else 0.0,
        "near_dup_rate": round(dup_count / float(total_results), 3) if total_results else 0.0,
        "unavailable_engine_mean": round(unavailable / float(len(QUERIES)), 2),
        "primary_top5_ratio": round(top5_primary / float(top5_total), 3) if top5_total else 0.0,
        "p50_latency_s": round(pct(50), 3),
        "p95_latency_s": round(pct(95), 3),
    }
    return metrics, per_query


def main():
    ap = argparse.ArgumentParser(description="Evaluate blood-search result quality")
    ap.add_argument("--bin", default="./blood-search")
    ap.add_argument("--save", default="")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    env = dict(os.environ)
    env["BLOOD_SEARCH_NO_DAEMON"] = "1"
    env["BLOOD_SEARCH_NO_CACHE"] = "1"
    metrics, per_query = evaluate(args.bin, env, args.verbose)
    print(json.dumps(metrics, indent=2))
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            json.dump({"metrics": metrics, "per_query": per_query}, fh, indent=2)
        print("saved " + args.save, file=sys.stderr)


if __name__ == "__main__":
    main()
