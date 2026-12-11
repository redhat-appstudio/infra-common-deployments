# kargo-infra-common

Kargo project for automated promotion of infrastructure-owned components deployed from `infra-common-deployments`. Part of the per-team `kargo-<team>-common` naming scheme for infra-common-deployments projects.

## Environments

| Environment | Ring| ArgoCD Source Path |
|---|---|---|
| `internal-staging` | Ring 1 | `components/<name>/internal-staging` |
| `internal-production` | Ring 2 | `components/<name>/internal-production` |
| `external-staging` | Ring 1 | `components/<name>/external-staging` |
| `external-production` | Ring 2 | `components/<name>/external-production` |

## Components

- [`argocd-infra-deployments`](./components/argocd-infra-deployments) — promotes the newest `components/argocd-infra-deployments/shared-resources/` reference into each environment's `shared-resources-ref/` directory
- [`kargo`](./kargo/) — promotes the newest Kargo Helm chart and hermetically-built Kargo & Dex images into each internal environment
- [`rover-group-sync`](./rover-group-sync/) — promotes the newest hermetically-built Rover Group Sync image into each internal environment

## Secrets

Git credentials are the platform-managed `kargo-promotion-credentials` (cloned into project namespaces by Kargo). The internal-staging ArgoCD reader token is the platform-managed `argocd-app-reader-token-common-staging` Secret replicated into the project namespace (see `platform/credentials/`). The internal-production ArgoCD reader token is the project-local `argocd-app-reader` ServiceAccount token.

## Access

Promoters are members of the `konflux-infra` group (see the `kargo-infra-common-promoter` ServiceAccount claims).
