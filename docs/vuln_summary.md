# Dependency vulnerability summary (pip-audit)

Total: 23 known vulnerabilities across 3 packages declared in `requirements.txt`.

| Package | Pinned | Fix-in | CVE/GHSA | Severity (qualitative) |
|---------|--------|--------|----------|------------------------|
| aiohttp | 3.10.10 | 3.13.4 | CVE-2024-52303, CVE-2024-52304, CVE-2025-53643, CVE-2025-69223–69230, CVE-2026-22815, CVE-2026-34513–34520, CVE-2026-34525 (20 CVEs) | DoS / request-smuggling / header injection / info-leak |
| python-dotenv | 1.0.1 | 1.2.2 | CVE-2026-28684 | Local symlink overwrite when `set_key()` is used |
| python-socketio | 5.11.4 | 5.14.0 | CVE-2025-61765 | Remote code execution via pickle deserialisation when used with a shared message queue |

Critical actions:
- Bump aiohttp to **>=3.13.4** to absorb every listed CVE.
- Bump python-socketio to **>=5.14.0** — the RCE applies once Redis/Kafka cluster mode is enabled (which the Project Omega architecture explicitly mandates).
- Bump python-dotenv to **>=1.2.2**.
