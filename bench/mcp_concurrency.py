"""Offline concurrency regression check. Run with the path to a built blood-search."""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class SlowSearch(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(0.35)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"results":[{"title":"Test","url":"https://example.org","content":"fixture"}]}')

    def log_message(self, *args):
        pass


def run(binary):
    with ThreadingHTTPServer(("127.0.0.1", 0), SlowSearch) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            env = dict(os.environ, BLOOD_SEARCH_MCP_WORKERS="4", BLOOD_SEARCH_NO_CACHE="1", BLOOD_SEARCH_NO_HYDRATE="0",
                       BLOOD_SEARCH_NO_DAEMON="0",
                       BLOOD_SEARCH_DAEMON_URL=f"http://127.0.0.1:{server.server_port}")
            requests = [{"jsonrpc":"2.0","id":i,"method":"tools/call",
                         "params":{"name":"search_web","arguments":{"query":f"test {time.time_ns()} {i}"}}}
                        for i in range(6)]
            requests.insert(1, {"jsonrpc":"2.0","id":"ping","method":"ping"})
            start = time.monotonic()
            result = subprocess.run([binary, "mcp"], env=env, input="".join(json.dumps(r)+"\n" for r in requests),
                                    text=True, capture_output=True, timeout=10, check=True)
            replies = [json.loads(line) for line in result.stdout.splitlines()]
            print(f"{time.monotonic()-start:.3f}s, reply IDs", [r["id"] for r in replies])
            assert len(replies) == 7 and {r["id"] for r in replies} == {*range(6), "ping"}
            assert all("example.org" in str(r["result"]) for r in replies if r["id"] != "ping")
            assert replies[0]["id"] == "ping", "slow search blocked ping"
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    run(sys.argv[1])
