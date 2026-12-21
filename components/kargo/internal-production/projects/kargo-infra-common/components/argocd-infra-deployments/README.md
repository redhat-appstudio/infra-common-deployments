# Argo CD (infra-deployments) promotions

One Warehouse, `argocd-infra-deployments`, records the shared-resources manifests from Git.

## Promotion flow

| Ring/Environment | Source | PR merge | Upstream soak | Argo CD targets |
|---|---|---|---|---|
| 1 (internal-staging) | Warehouse | Automatic after CI | None | `kflux-c-stg-i01` |
| 2 (internal-production) | Verified Ring 1 | Manual | 24h | `kflux-c-prd-i01` |

Ring 1 merges automatically only after GitHub checks and every `ci/prow/*` status (currently `ci/prow/yamllint`) succeed, matching the existing `ring-1-staging` Stage. Ring 2 skips Prow because a person merges the PR manually.

## What changes in Git

Each promotion clones current `main` into `./src` and the selected Freight's Git commit into `./freight`. Preparation replaces only the target environment's `shared-resources-ref` from the `shared-resources` directory in the Freight checkout. Environment-specific values are preserved.

Every environment reconstructs the same Freight bundle; it never copies a moving previous-environment reference. Shared tasks handle PR publication, CI, merging and readiness. PR descriptions show the source Git commit.

## Limits

- Soak follows the infrastructure peer policy. Kargo measures time while Freight is current in the upstream Stage; frequent newer promotions can delay eligibility.
- Shared readiness requires the exact merge revision; later commits on `main` can cause a timeout even when the component is healthy.

See the [shared workflow guide](../../../../shared/promotion-tasks/README.md) for task contracts, CI policy and troubleshooting.
