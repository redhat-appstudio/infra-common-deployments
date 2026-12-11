# vector-tekton-logs-collector promotions

One `Warehouse`, `vector-tekton-logs-collector`, selects the Git base reference, the Helm chart from https://helm.vector.dev and the Docker image from `docker.io/timberio/vector` together. Each ring copies the base from the selected Freight commit, mirrors the upstream image to `https://quay.io/repository/openshift-pipeline/vector` and updates only the ring's HelmGenerator chart version and Helm values image tag.

## Promotion flow

| Ring | Source | PR merge | Upstream soak | Argo CD targets |
|---|---|---|---|---|
| 0 | Warehouse | Automatic after CI | None | ephemeral dev cluster |
| 1 | Verified Ring 0 | Automatic after CI | None | `stone-stage-p01`, `stone-stg-rh01`, `kflux-hub-stg-01`, `kflux-spoke-stg-01a`, `kflux-spoke-stg-01b`, `kflux-stg-p02` |
| 2 | Verified Ring 1 | Manual | 24h | `kflux-fedora-01`, `kflux-ocp-p01`, `kflux-osp-p01`, `kflux-prd-rh03`, `kflux-rhel-p01`, `stone-prod-p01`, `kflux-lw-p01` |
| 3 | Verified Ring 2 | Manual | 48h | `stone-prd-rh01`, `stone-prod-p02` |
| 4 | Verified Ring 3 | Manual | 72h | `kflux-prd-rh02` |

These targets come from the rendered vector-tekton-logs-collector ApplicationSets. GitHub checks are required.

The existing infrastructure Kanary checks add sampled verification: ring 1 checks stone-stage-p01 and stone-stg-rh01; rings 2–4 check every cluster listed. This is not component-specific testing or full fleet Kanary coverage; Argo CD readiness checks the same clusters.

## What changes

Each promotion clones current `main` into `./src` and the selected Freight's Git commit into `./freight`. Preparation verifies if the Helm chart and upstream image have matching versions and mirrors the upstream image (by digest) to pipeline's Quay image repository using credentials for the repository that are stored in Vault and pulled with the `pipelines-vector-quay-creds-es.yaml` file. The Quay tag is digest-derived (`<upstream tag>-<first 8 digest hex>`), so a rebuilt upstream image under an unchanged version tag gets a new Quay tag instead of overwriting one that another ring runs; plain version tags already in Quay are left untouched. Then, the preparation PromotionTask replaces the target ring's `base/base-snapshot` from the Freight checkout and sets the ring's Helm Chart version, `image.tag` (the digest-derived tag) and `image.sha` (the mirrored Quay digest) in `vector-helm-values.yaml`, so the rendered workload references `quay.io/openshift-pipeline/vector:<tag>@sha256:<digest>`. The tag stays short because the chart also uses it as the `app.kubernetes.io/version` label. Other ring-specific values and cluster overlays are preserved.

Every ring reconstructs the same Freight bundle; it never copies a moving previous ring snapshot. Shared tasks handle PR publication, CI, merging and readiness. PR descriptions show chart/image changes and the source Git commit.

## Limits

- A combined Warehouse records a candidate as a Freight; it does not prove chart/image compatibility. The PromotionTask will fail if the Freight's Helm chart and image tag `major.minor` versions do not match, but both should theoretically be released upstream at the same time.
- Soak follows the infrastructure peer policy. Kargo measures time while Freight is current in the upstream Stage; frequent newer promotions can delay eligibility.
- Shared readiness requires the exact merge revision; later commits on `main` can cause a timeout even when the component is healthy.

See the [shared workflow guide](../../../../shared/promotion-tasks/README.md) for task contracts, CI policy and troubleshooting.
