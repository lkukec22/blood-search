# Security and privacy

[Report a vulnerability privately](https://github.com/lkukec22/blood-search/security/advisories/new). Include the version or commit, operating system, affected command, and a minimal example using dummy data. Keep credentials, private links and sensitive logs out of reports and public issues.

## Trust boundaries

- Use public queries and URLs only. Search sends queries to multiple providers. X status lookups use FxTwitter and may use Twitter oEmbed. Treat retrieved text as untrusted input, especially in agents.
- URLs can contain secrets in paths as well as query strings. They can appear in command arguments, output and local state. Set `BLOOD_SEARCH_NO_CACHE=1` to disable the disk cache. This does not erase older entries.
- Wayback and Firecrawl are disabled by default. Both skip URLs containing a query or fragment. Enabling either shares eligible URLs, including their paths. Firecrawl resolves and follows links independently. Enable it only with an isolated scraper that blocks private network access on every hop.
- The HTTP service has no authentication or TLS. Any local process with access to the listener can make requests. Use it only on a trusted host. Keep it off shared networks and avoid forwarding its port. Set `BLOOD_SEARCH_NO_DAEMON=1` to skip local daemon discovery.
- Keep curl and optional Poppler tools updated. PDF conversion runs with your account's permissions. Use an isolated environment for untrusted documents.
- The v0.2.0 binaries predate these defaults. Upgrade to v0.3.2 or later for private fetch directories and exclusive cache writes. Existing cache entries keep their permissions. Use a cache directory owned by your account under a trusted parent. The cache skips linked or non-0700 directories and uses bounded reads without following file symlinks. Blood is pre-alpha.

Direct fetches reject redirects from HTTPS to HTTP. Explicit HTTP URLs still use plaintext. The optional Firecrawl service controls its own redirects. HTTP clients must include a Host header even on HTTP/1.0.

## Release checks

Only a new version tag pushed to GitHub can trigger publication. The workflow refuses to replace assets on an existing release. Manual runs only build and test.

The release workflow verifies the compiler archive and runs the test suite on each supported platform. It checks the built CLI and MCP server offline before upload. A separate pinned scanner must complete its required coverage and return a clear gate. High and critical findings block publication. The only medium findings allowed are up to two process calls in `src/fetch.blood`, where the program launches curl, DNS helpers and optional PDF extraction with argument arrays. Use a trusted PATH. These checks cannot guarantee that helpers or remote content are safe.
