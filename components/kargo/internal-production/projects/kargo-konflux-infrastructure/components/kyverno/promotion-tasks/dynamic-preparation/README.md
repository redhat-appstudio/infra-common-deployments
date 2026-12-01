# Dynamic Kyverno preparation

This draft renders a native Kargo PromotionTask. Helm emits 128 indexed slots
when rendering the task manifest. During each promotion the task resolves the
selected ring's Git tree at the commit returned by Kargo's clone step, and its
`discover` step supplies the sorted overlay paths as an output. Cluster names
are supplied by the tree. Each populated slot uses Kargo's built-in
`yaml-parse`, `kustomize-set-image` and `yaml-update` steps on the existing
checkout. An empty Kustomization without a Helm generator is a placeholder.
Incomplete active overlays, an oversized inventory, and a truncated tree fail
preparation. The task returns `prepared: yes` only after all active slots
complete their chart updates.

```sh
helm template kyverno-dynamic ./components/kargo/internal-production/projects/kargo-konflux-infrastructure/components/kyverno/promotion-tasks/dynamic-preparation \
  --namespace kargo-konflux-infrastructure
```

The Stage calls the task after cloning the deployment repository, resolving the
release pair and checking the companion images. The task uses the existing
GitHub repository credential to read tree metadata.

```yaml
- task:
    name: prepare-kyverno-ring-overlays
  as: prepare
  vars:
    - name: srcPath
      value: ${{ vars.srcPath }}
    - name: baseCommitSHA
      value: ${{ outputs['clone'].commits[vars.srcPath] }}
    - name: targetRing
      value: ${{ vars.targetRing }}
    - name: imageTag
      value: ${{ imageFrom('quay.io/konflux-ci/kyverno/kyverno').Tag }}
    - name: chartVersion
      value: ${{ outputs['resolve-release::result'].chartVersion }}
```

The existing publisher can consume `outputs['prepare::result'].prepared` and
`prSummary` and commit the changes with its existing signing and PR flow.
The result's `targets` array is available for readiness verification. Validate
that each target maps to a deployed Argo CD Application and remove the
readiness check's current 15-target restriction before enabling larger rings.
Ring 0 continues to update its shared base.

The draft is opt-in. The active Stage templates still use the current
promotion tasks. Before integration, validate the rendered task and the
expanded Promotion on a Kargo test instance. The resource opts into Argo CD
server-side apply because the generated manifest exceeds the size limit of a
client-side last-applied annotation.
