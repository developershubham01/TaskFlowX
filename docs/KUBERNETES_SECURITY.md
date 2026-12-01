# Kubernetes Security Hardening

- **Non-Root Pods & Containers**: `runAsNonRoot: true`, `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `automountServiceAccountToken: false`.
- **NetworkPolicies**: `templates/networkpolicy-and-rbac.yaml` restricts ingress to same-release pods and `ingress-nginx`. Requires a NetworkPolicy-enforcing CNI (e.g. Calico/Cilium) in production; local Docker Desktop/kubenet may not enforce NetworkPolicy rules.
- **Internal-Only Dependencies**: PostgreSQL, RabbitMQ, and Redis have `ClusterIP` services only and are never exposed on the Ingress.
- **Trivy Config Scan**: `reports/security/trivy_k8s_config.json` (`exit 0`).
