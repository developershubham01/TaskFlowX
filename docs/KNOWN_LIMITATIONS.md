# TaskFlowX — Known Limitations

1. **Public Production Blocked by Frontend Base Image CVEs**: `taskflowx-frontend:latest` still reports 4 CRITICAL `nginx 1.30.6-r1` CVEs (`CVE-2026-113425`, `CVE-2026-121810`, `CVE-2026-123007`, `CVE-2026-123633`) until `nginxinc/nginx-unprivileged:stable-alpine` ships `1.30.7-r0`.
2. **Backend Debian Base Image CVEs**: `taskflowx-api:latest` has 53 HIGH OS-level CVEs in Debian 13 (`trixie`) packages with `FixedVersion: NONE` upstream.
3. **HPA / KEDA / ServiceMonitor Runtime Unverified**: Local Docker Desktop Kubernetes lacks `metrics-server`, KEDA, and Prometheus Operator CRDs (`kubectl top nodes` fails), so autoscaling manifests are Helm-validated only.
4. **Remote GitHub Actions Unverified**: `.github/workflows/{ci,docker-build,deploy}.yml` have not been executed on GitHub-hosted runners.
5. **Coverage Below Stretch Targets**: Backend is at 82% statements / 62% branches (79% combined vs. 85% target); Frontend is at 69.89% lines (vs. 80% target).
6. **Non-Linear Worker Scaling on Tiny Tasks**: On 18 lightweight ~25ms tasks, scheduler/outbox polling intervals (~5s total) dominate wall-clock time (`4.84s` for 1 worker vs `4.94s` for 3 workers).
7. **At-Least-Once External Side Effects**: Fencing tokens protect PostgreSQL state, but external side effects inside user tasks must be designed idempotently.
8. **Missing Live Grafana / K8s UI Screenshots**: Grafana (`:3000`) was not reachable on the host during the Phase 12 screenshot capture pass, and no Kubernetes Dashboard UI is deployed.
