# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability in TaskFlowX, please report it privately to the repository maintainer via GitHub Security Advisories rather than opening a public issue.

## Current Deployment Gate
- **Local / Isolated Verification**: Verified on Docker Compose and Docker Desktop Kubernetes.
- **Public Production Deployment**: **BLOCKED** until `taskflowx-frontend:latest` is rebuilt on an upstream `nginxinc/nginx-unprivileged` image containing `nginx 1.30.7-r0+` to resolve 4 CRITICAL `nginx 1.30.6-r1` CVEs (`CVE-2026-113425`, `CVE-2026-121810`, `CVE-2026-123007`, `CVE-2026-123633`).

See [docs/FINAL_SECURITY_REPORT.md](docs/FINAL_SECURITY_REPORT.md) for full scan results.
