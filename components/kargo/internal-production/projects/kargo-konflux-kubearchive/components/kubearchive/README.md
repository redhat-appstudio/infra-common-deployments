# Kubearchive Promotions

## Promotion flow

> Since Kargo only picks up changes to the `components/kubearchive/base/` folder in the infra-deployments repository, make sure to follow the steps recorded in the [Upgrade section of the README](https://github.com/redhat-appstudio/infra-deployments/tree/main/components/kubearchive#promoting-changes) when making changes to trigger Kargo promotions.

| Ring | Source | PR merge | Upstream soak | Argo CD targets |
|---|---|---|---|---|
| 0 | Warehouse | Automatic after CI | None | ephemeral dev cluster |
| 1 | Warehouse | Verified Ring 0 | None | `stone-stage-p01`, `stone-stg-rh01`, `kflux-hub-stg-01`, `stone-stg-p02` |
| 2 | Verified Ring 1 | Manual | 24h | `kflux-fedora-01`, `kflux-ocp-p01`, `kflux-osp-p01`, `kflux-prd-rh03`, `kflux-rhel-p01`, `stone-prod-p01`, `kflux-lw-p01` |
| 3 | Verified Ring 2 | Manual | 48h | `stone-prd-rh01`, `stone-prod-p02` |
| 4 | Verified Ring 3 | Manual | 72h | `kflux-prd-rh02` |

These targets come from the rendered Kubearchive staging/production ApplicationSets. Production auto-promotion creates the proposal; it does not merge it. Every ring waits for all its Argo CD Applications to be healthy and synchronized after the confirmed merge. Argo CD auto-sync is enabled in the source ApplicationSets.

The existing infrastructure Kanary checks add sampled verification: staging checks `stone-stage-p01` and `stone-stg-rh01`; production checks Ring 2's `stone-prod-p01`, `kflux-fedora-01`, `kflux-prd-rh03`, Ring 3's `stone-prd-rh01`, and Ring 4's `kflux-prd-rh02`. This is not kubearchive-specific testing or full fleet Kanary coverage; Argo CD readiness checks every target listed above.

## What changes in Git

Each promotion clones current `main` into `./src` and the selected Freight's Git commit into `./freight`. Preparation replaces only the target ring's `base/base-snapshot/` from the `base/` folder of the Freight checkout, then updates all `CronJob`s in the target ring's `base/` folder and sub-folders with the version read from the Freight's `base/VERSION.yaml`. Lastly, the promotion task updates schema migration job name in target ring's  `schema-migration-job-name-patch.yaml` patch file with the Freight's version and the migration version found in the ring's Kustomize file.

Every ring reconstructs the same Freight bundle; it never copies a moving previous-ring snapshot. Shared tasks handle PR publication, CI, merging and readiness. PR descriptions show chart/image changes and the source Git commit.

## Limits

- Schema changes associated with version upgrades are not covered by Kargo. Please follow the process outlined in the component's [Upgrade section of the README](https://github.com/redhat-appstudio/infra-deployments/tree/main/components/kubearchive#upgrading)to incorporate those changes into a promotion.
- Soak follows the infrastructure peer policy. Kargo measures time while Freight is current in the upstream Stage; frequent newer promotions can delay eligibility.
- Shared readiness requires the exact merge revision; later commits on `main` can cause a timeout even when the component is healthy.

See the [shared workflow guide](../../../../shared/promotion-tasks/README.md) for task contracts, CI policy and troubleshooting.
