# Kyverno Promotions

One Warehouse tracks the SHA-tagged kyverno image from Quay. The promotion resolves the upstream chart's `version` and `appVersion` from the exact source revision pinned by the selected Konflux image, then verifies that exact pair exists in the published Helm repository before changing manifests. This avoids selecting the chart independently from the image. The kyverno SHA sets **all image tags**. The other 4 images (kyverno-init, kyverno-background, kyverno-cleanup, and kyverno-cli) are not selected independently: the promotion tasks wait up to two hours
for that exact tag to appear in the public Quay repository before making changes with Git.


| **Note**: Because Kyverno has its image tags at the cluster level instead of the ring level, the creation of a new cluster will require the hosting ring's PromotionTask to be updated with steps for the new cluster. See the [template PromotionTask](./template-pt.yaml) for details.

## Rings and Approvals

| Ring | Merge policy | Upstream soak | Argo CD targets |
|---|---|---|---|
| 0 | Automatic after GitHub checks | None | Shared base with no fixed Argo CD target list. The `chainsaw` validation overlay is promoted too but is not an Argo CD target |
| 1 | Automatic after GitHub checks | None | Discovered active overlays. Currently `stone-stage-p01`, `stone-stg-rh01`, `kflux-stg-p02`, `kflux-hub-stg-01` |
| 2 | Manual | 24h | `kflux-lw-p01`, `kflux-fedora-01`, `kflux-ocp-p01`, `kflux-osp-p01`, `kflux-prd-rh03`, `kflux-rhel-p01`, `stone-prod-p01` |
| 3 | Manual | 48h | `stone-prd-rh01`, `stone-prod-p02` |
| 4 | Manual | 72h | `kflux-prd-rh02` |

Ring 0 receives Freight directly. Each later ring takes verified Freight from its predecessor. Auto-promotion is enabled for every ring. Production creates a pull request and waits for a human to merge it. The Stages skip the dedicated Prow gate and keep their existing GitHub CI policy.

Readiness checks run after merge in Rings 1–4. Ring 1 checks the active overlays found by preparation. The empty `kflux-spoke-stg-01a` and `kflux-spoke-stg-01b` overlays deploy no Kyverno resources. The infrastructure Kanary templates add sampled verification. Ring 1 checks `stone-stage-p01`. Ring 2 checks `stone-prod-p01`, `kflux-fedora-01` and `kflux-prd-rh03`. Ring 3 checks `stone-prd-rh01`. Ring 4 checks `kflux-prd-rh02`.

## What a Promotion Changes

Each ring prepares the selected Freight against current `main`:

1. Verify that each of the 4 other image repositories has an image with the same SHA tag as the kyverno image.
2. Verify that each cluster's Kustomize file already has the necessary 5 kyverno image entries.
3. Resolve and verify the matching Helm chart version and app version against the exact upstream source commit.
4. Set all 5 kyverno images (in each cluster's Kustomize file) to the selected image SHA and update each cluster's Helm generator to the paired chart version.
5. Use shared tasks for PR publication, CI, merge and Argo CD readiness. PR descriptions include the chart version, app version, and source revision.

Helm values stay in their existing cluster locations and are not copied across rings. The chart version in each Helm generator is updated with its matching image promotion.

## Operational limits

- A kyverno image is a candidate, not a coordinated release transaction across all image repos. Ring 0 and staging validate the combination before production approval.
- The other image checks uses the public Quay API, not the shared GitHub PAT. It polls every two minutes only while waiting, with a two-hour limit per promotion.
- A permanently missing image tag blocks promotion. Inspect the companion builds or choose another Freight; do not bypass the check.
- Soak follows the infrastructure peer policy. It counts time while Freight is current in its upstream Stage; frequent replacements can delay eligibility.

## HTTP preparation in Rings 0 and 1

`prepare-kyverno-ring-via-github` is a regular Kargo PromotionTask. It reads
the GitHub `main` revision and the selected ring tree, then uses Kargo
expressions to assemble one set of file changes. The task expects the current
Kyverno YAML layout and fails before creating a branch if an active overlay
is incomplete or uses a different image or chart layout. It skips empty
spoke placeholders. In Ring 0 it prepares the shared base and the
`chainsaw` validation overlay, so the Kyverno used by the Chainsaw tests
is bumped in step with the deployed one.

For an evaluation, pass `targetRing`, `imageTag`, and the `chartVersion` from
the release-pair resolver. The default `writeRemote: 'no'` returns the base
SHA, targets, and changed-file count without making GitHub writes. With
`writeRemote: 'yes'`, the task uses the existing repository credential to
create a scratch ref at the pinned SHA and submit one GraphQL commit.
It requires the expected parent and outputs the branch and commit SHA. The
Stage clones that exact commit and supplies
it to the existing publisher, which verifies and pushes it to the reusable
PR branch. The existing CI, merge and readiness tasks run afterward.
If writing the commit returns an ambiguous error, inspect the scratch
branch before retrying.

The Stage resolves the chart and verifies the companion images before
enabling remote writes. A plan with zero changes is published as a no-op
and creates no branch. Ring 1 blocks plans with more than 15 targets before
making a remote write because the shared readiness task has that limit.
Rings 2–4 use their existing per-cluster preparation.

See the [shared workflow guide](../../../../shared/promotion-tasks/README.md)
for task contracts and troubleshooting.
