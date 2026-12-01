# Discover Kyverno overlays during promotion

The preparation helper discovers the immediate cluster directories within one
ring of a pinned `infra-deployments` checkout. Each deployed overlay must
contain a Kustomization and a Kyverno Helm generator. Empty spoke placeholders
are excluded. Ring 0 prepares only `base`.

Run with Python 3 and PyYAML. Supply the exact image tag and chart version
already validated by the Kyverno release-pair task.

```sh
python3 hack/kyverno-ring-preparation/prepare.py \
  --checkout /path/to/infra-deployments \
  --ring ring-1 \
  --image-tag <full-source-sha> \
  --chart-version <matching-chart-version> \
  --output /tmp/kyverno-ring-1.tar.gz
```

The archive contains only the updated `kustomization.yaml` and
`kyverno-helm-generator.yaml` files, with paths relative to the selected ring
directory. The JSON on stdout lists the overlays considered for the promotion.
The helper validates the entire ring before producing the archive and leaves
the input checkout untouched.

## Kargo integration

Use a preparation runner with read-only Git access to check out the exact base
revision from Kargo and run this helper. Kargo downloads the resulting archive,
extracts it into an isolated directory, and applies the allowed paths within
the selected ring. Bind the artifact to the base revision, ring, validated
image tag and chart version before applying it. Reject unexpected paths and
validate the resulting diff before the existing signed commit and promotion
PR steps run.

Pass the discovered targets into the post-merge readiness check after
validating them against the expected Argo CD Applications. The existing
readiness task accepts at most 15 targets. Use batches and require every batch
to pass before enabling this for larger rings. Ring 0 keeps its CI gate.

This draft implements the preparation helper. It adds no running service,
credentials, or changes to the deployed promotion templates.

```sh
python3 -B -m unittest discover -s hack/kyverno-ring-preparation
```
