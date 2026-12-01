# Container Security Remediation Report — Phase 11

**Date**: 2026-12-01  
**Scanner**: Trivy (`aquasec/trivy:latest`)  
**Reports**: `reports/security/trivy_api_image.json`, `trivy_api_image_after.json`, `trivy_frontend_image.json`, `trivy_frontend_image_after.json`

## Before-and-After Vulnerability Counts

| Image | Before (Crit / High / Med / Low) | After (Crit / High / Med / Low) | Remediation Applied |
|---|---|---|---|
| `taskflowx-frontend:latest` | **5 / 23 / 20 / 53** (101) | **4 / 2 / 4 / 0** (10) | `apk update && apk upgrade --no-cache` in `frontend/Dockerfile` (patched `brotli-libs 1.2.1-r0`, `libcrypto3`/`libssl3 3.5.10-r0`, `curl 8.23.0-r0`, `libexpat 2.11.0-r0`, `libxml2 2.13.9-r5`) |
| `taskflowx-api:latest` | **0 / 54 / 90 / 86** (+11 Unk) | **0 / 53 / 90 / 86** (+9 Unk) | `apt-get update && apt-get upgrade -y` in `backend/Dockerfile` (upgraded `libzstd1`, `login.defs`, `passwd`) |

## Remaining Unresolved CVEs & Release Gate Impact

- **`taskflowx-frontend:latest` (4 CRITICAL, 2 HIGH)**:
  - `nginx` `1.30.6-r1` (`CVE-2026-113425`, `CVE-2026-121810`, `CVE-2026-123007`, `CVE-2026-123633` — fixed in `1.30.7-r0`). The pinned `nginxinc/nginx-unprivileged:stable-alpine` digest bundles `nginx` from nginx's repository and cannot be upgraded via Alpine `apk` until upstream publishes a `1.30.7` base image.
  - **Public Production Gate**: **BLOCKED** for public production deployment until `nginxinc/nginx-unprivileged` ships `1.30.7-r0` (safe for isolated local/dev verification).
- **`taskflowx-api:latest` (0 CRITICAL, 53 HIGH)**:
  - Remaining HIGH CVEs are in Debian 13 (`trixie`) base utilities (`bsdutils`, `libblkid1`, `libmount1`, `libacl1`, etc.) with `FixedVersion: NONE` upstream.
