#!/usr/bin/env bash
# Scan the checked-out source before publishing artifacts.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gh release download v0.15.2 --repo hashgraph-online/blood-scanner \
  --pattern blood-scanner-linux-x86_64 --output "$tmp/scan"
echo "7e6c4541fe5142d6846c786a4d0839213c752527538bfe0424eabc6eb99595b4  $tmp/scan" | sha256sum -c -
chmod 700 "$tmp/scan"
unset GH_TOKEN GITHUB_TOKEN
"$tmp/scan" scan . --format json --output "$tmp/report.json" >/dev/null
jq '{gate:.decision.gate, score:.decision.score, severityCounts, coverage}' "$tmp/report.json"
jq -e '.schemaVersion == "blood-scan-result.v2" and .coverage.complete == true
  and .decision.gate == "clear" and .severityCounts.critical == 0
  and .severityCounts.high == 0 and .severityCounts.medium <= 2
  and all(.evidence[] | select(.severity == "medium");
          .ruleId == "PROCESS_EXEC" and .file == "src/fetch.blood")' "$tmp/report.json" >/dev/null
