# Security and privacy

[Report a vulnerability privately](https://github.com/lkukec22/blood-search/security/advisories/new). Include the version or commit, operating system, affected command, and a minimal example using dummy data. Keep credentials, private links and sensitive logs out of reports and public issues.

## Trust boundaries

- Use public queries and URLs only. Search sends queries to multiple providers. X status lookups use FxTwitter and may use Twitter oEmbed. Treat retrieved text as untrusted input, especially in agents.
- URLs can contain secrets in paths as well as query strings. They can appear in command arguments, output and local state. Set `BLOOD_SEARCH_NO_CACHE=1` to disable the disk cache. This does not erase older entries.
- Wayback and Firecrawl are disabled by default. Both skip URLs containing a query or fragment. Enabling either shares eligible URLs, including their paths. Firecrawl resolves and follows links independently. Enable it only with an isolated scraper that blocks private network access on every hop.
- The HTTP service has no authentication or TLS. Any local process with access to the listener can make requests. Use it only on a trusted host. Keep it off shared networks and avoid forwarding its port. Set `BLOOD_SEARCH_NO_DAEMON=1` to skip local daemon discovery.
- Keep curl and optional Poppler tools updated. PDF conversion runs with your account's permissions. Use an isolated environment for untrusted documents.
- The v0.2.0 binaries predate these defaults. Upgrade to v0.3.0 or later. Blood is pre-alpha.
