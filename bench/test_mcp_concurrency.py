"""Regression tests for the offline MCP concurrency check."""
import importlib.util
import os
import stat
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("mcp_concurrency", HERE / "mcp_concurrency.py")
MCP_CONCURRENCY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MCP_CONCURRENCY)

# Minimal stand-in for the server: it fails unless the bench forces daemon use, which is how the
# real binary behaves when BLOOD_SEARCH_NO_DAEMON=1 leaks in and bypasses the local fixture.
FAKE_SERVER = """#!/usr/bin/env python3
import json
import os
import sys

no_daemon = os.environ.get("BLOOD_SEARCH_NO_DAEMON", "0")
isolated = no_daemon not in ("1", "true") and bool(os.environ.get("BLOOD_SEARCH_DAEMON_URL"))
replies = []
for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "ping":
        replies.append({"jsonrpc": "2.0", "id": request["id"], "result": {}})
        continue
    text = "https://example.org" if isolated else "offline fixture bypassed"
    replies.append({
        "jsonrpc": "2.0",
        "id": request["id"],
        "result": {"content": [{"type": "text", "text": text}], "isError": not isolated},
    })
replies.sort(key=lambda reply: 0 if reply["id"] == "ping" else 1)
for reply in replies:
    print(json.dumps(reply))
"""


class McpConcurrencyTest(unittest.TestCase):
    def test_run_ignores_ambient_no_daemon(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "fake-blood-search"
            binary.write_text(FAKE_SERVER, encoding="utf-8")
            binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
            previous = os.environ.get("BLOOD_SEARCH_NO_DAEMON")
            os.environ["BLOOD_SEARCH_NO_DAEMON"] = "1"
            try:
                MCP_CONCURRENCY.run(str(binary))
            finally:
                if previous is None:
                    os.environ.pop("BLOOD_SEARCH_NO_DAEMON", None)
                else:
                    os.environ["BLOOD_SEARCH_NO_DAEMON"] = previous


if __name__ == "__main__":
    unittest.main()
