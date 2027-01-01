# Examples

- [`basic_search.sh`](basic_search.sh): runnable CLI tour covering general, `it` and `rare`
  search, `fetch` with `--find`, zero-auth X/Twitter status fetch, the MCP stdio server and
  the SearXNG-compatible HTTP daemon.

```sh
blood build -o blood-search
./examples/basic_search.sh
```

Blood 0.0.28 compiles only the `src/` folder declared in `package.blood`, so this `examples/`
folder holds a shell usage example rather than a second program inside the library package.
Publishing a separate runnable Blood program is best done as its own workspace member.
