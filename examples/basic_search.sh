#!/usr/bin/env bash
# Runnable examples for the blood-search CLI.
#
# Build first (or download a release binary), then from the repo root:
#
#   blood build -o blood-search
#   ./examples/basic_search.sh
#
# Override the binary with BLOOD_SEARCH_BIN=/path/to/blood-search.

set -euo pipefail

BIN="${BLOOD_SEARCH_BIN:-./blood-search}"
if [[ ! -x "$BIN" ]]; then
  echo "blood-search binary not found at $BIN (run: blood build -o blood-search)" >&2
  exit 1
fi

echo "== 1. General search (Markdown) =="
"$BIN" --no-hydrate --limit=3 "raft consensus"

echo
echo "== 2. Developer search (compact JSON) =="
"$BIN" --cat=it --compact --no-hydrate --limit=3 "sqlite fts5"

echo
echo "== 3. Rare-context search =="
"$BIN" --cat=rare --no-hydrate --limit=3 "spaced repetition"

echo
echo "== 4. Fetch one page as Markdown, jumping to a term =="
"$BIN" fetch https://example.com --find=example --max-chars=1000

echo
echo "== 5. Fetch an X/Twitter status without auth (FxTwitter + oEmbed) =="
"$BIN" fetch https://x.com/jack/status/20 --max-chars=1000

echo
echo "== 6. MCP server and SearXNG daemon =="
echo '  {"mcpServers":{"blood_search":{"command":"'"$BIN"'","args":["mcp"]}}}'
echo "  $BIN serve --bind 127.0.0.1:8888"
echo '  curl -s "http://127.0.0.1:8888/search?format=json&q=raft&limit=3"'
