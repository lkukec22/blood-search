"""Offline release checks against the actual platform binary."""
import json
import subprocess
import sys

binary, version = sys.argv[1:]
def run(*args, data=""):
    return subprocess.run([binary, *args], input=data, capture_output=True,
                          text=True, timeout=10)

result = run("--version")
if result.returncode or result.stdout.strip() != f"blood-search {version}":
    sys.exit("Binary and package versions differ")
for address in ("0.0.0.0:8888", "192.168.1.1:8888"):
    result = run("serve", "--bind", address)
    if result.returncode != 2:
        sys.exit("Non-loopback bind did not fail validation")

def request(i, name, args):
    return json.dumps(dict(jsonrpc="2.0", id=i, method="tools/call",
                           params=dict(name=name, arguments=args)))

lines = [request(1, "search_web", {"query": "q" * 8193}),
         request(2, "fetch_smart", {"url": "http://127.0.0.1/"}),
         json.dumps(dict(jsonrpc="2.0", id=3, method="ping"))]
result = run("mcp", data="\n".join(lines) + "\n")
replies = {r["id"]: r for r in map(json.loads, result.stdout.splitlines())}
first, second, third = replies.get(1), replies.get(2), replies.get(3)
if (result.returncode or not first or not second or not third
        or first["error"]["code"] != -32602
        or second["result"]["isError"] is not True
        or third["id"] != 3 or "result" not in third):
    sys.exit("MCP validation or recovery failed")
