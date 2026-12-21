# Shared Kargo promotion tasks

Kargo promotes a selected release by changing Git configuration, opening a pull
request, checking CI, merging, and checking the deployment. A release is called
**Freight**; a deployment step such as Ring 0 or Ring 1 is called a **Stage**.

The playground, Konflux Operator and Vanguard components use the shared tasks
described here. Notification Controller Ring 0 remains a passthrough. Other
projects keep their existing workflows until they are migrated.

## How it works

```text
Stage
  1. Clone the deployment repository
  2. Prepare the component's image, chart or manifest changes
  3. Publish a pull request
  4. Wait for the configured CI checks
  5. Merge automatically, or wait for a human to merge
  6. Check the configured Argo CD Applications, when required
  7. Run the Stage's configured verification, when present
```

**The Stage owns policy:** which Freight to use, which ring to update, whether
Prow is required, how the PR is merged, and which clusters to check.

**The component task owns the change:** updating image tags, chart versions or
manifests. It edits the same checkout that the publication task commits.

**The shared tasks own the repeated work:** publication, CI, merge and deployment
readiness. Kargo tasks cannot call other tasks, so the Stage connects them.
These tasks default to `redhat-appstudio/infra-deployments` (branch `main`); set `githubOrg`
& `githubRepo` to target another repository.

## Current policies

| Component | Ring | Merge | Prow | Argo CD readiness |
|---|---|---|---|---|
| Playground | 0 | Automatic | Disabled | None; Git-only promotion |
| Playground | 1 | Automatic | Disabled | `stone-stg-rh01`, `stone-stage-p01` |
| Konflux Operator | 0 | Automatic | Required | None; Git-only promotion |
| Konflux Operator | 1 | Automatic | Disabled | `stone-stage-p01` |
| Konflux Operator | 2 | Automatic | Disabled | `kflux-fedora-01`, `kflux-ocp-p01`, `kflux-osp-p01`, `kflux-prd-rh03`, `stone-prod-p01`; production Kanary for ~24h |
| Konflux Operator | 3 | Automatic | Disabled | `stone-prd-rh01`; production Kanary for ~24h |
| Konflux Operator | 4 | Automatic | Disabled | `kflux-prd-rh02`; production Kanary for ~24h |

Operator Ring 0 requires `^ci/prow/konflux-ring-deployments-conformance-tests$`.
Operator Ring 1 also runs Kanary and conformance verification on
`stone-stage-p01`, with single-architecture Kanary signals.
All four operator rings with Kanary verification (1–4) use a 40-minute initial
delay and 36 checks at 40-minute intervals, completing after approximately 24
hours, with a seven-failure limit. These timing overrides are local to the
operator Stages.
Ring 2 runs production Kanary on all five ring 2 clusters listed above.
Ring 3 sources verified Freight from Ring 2, then runs
production Kanary on `stone-prd-rh01` and `stone-prod-p02`, with an expected
cluster count of two.
Argo CD readiness checks target the operator deployment on `stone-prd-rh01`;
its promotion PR merges automatically after required checks pass.

All Operator rings enable automatic promotion initiation and automatic PR
merging after required checks pass. No Operator ring requires a source soak time;
Rings 1–4 retain their Kanary verification windows. Existing Promotions keep their
expanded steps; create a new Promotion after reconciliation to use a changed merge policy.

The shared publisher uses `github-push` for all callers so trusted Kargo-signed
commits are attributed and signed by the GitHub App.
Operators must populate the signing-key Vault records and confirm sync on the
executing controller; see [commit signing and Vault setup](../../docs/commit-signing.md).

## Start here when adding a component

Use the [playground Ring 1 Stage](../../projects/kargo-production-playground/components/dummy-deployment/stages/ring-1-stage.yaml)
as a complete example. For mandatory Prow, see the
[Operator Ring 0 Stage](../../projects/kargo-konflux-core/components/konflux-operator/stages/ring-0-stage.yaml).

1. Keep the component's Freight sources, shard and verification settings in its Stage.
2. Clone the repository, then run a component preparation task against that checkout.
3. Return `prepared: "yes"` only after all required edits succeed.
4. Call publication, CI and merge in that order, forwarding their explicit result outputs.
5. Set `mergeMode` and `skipProwChecks` explicitly. When Prow is enabled, supply its required suite.
6. Add one readiness call for the component and its cluster list when the ring needs deployment verification.
7. Render the affected project, validate its expressions, and exercise the workflow before wider adoption.

Image updates must use the selected Freight. Manifest-copy components must use an
immutable source revision; copying from the current `main` can deploy different
content from the release selected for promotion.

A component may pass its own variables, such as `prevRing`, to its preparation
task. The Operator does not use `prevRing`: it writes the selected image tag and
manifest ref directly into each target ring's invariant kustomization.

### Choosing Prow

Use string values: `skipProwChecks: "false"` requires Prow; `"true"` disables it.
When forwarding the Stage variable into a task, use:

```yaml
- name: skipProwChecks
  value: ${{ quote(vars.skipProwChecks) }}
```

`quote()` prevents Kargo from converting the string into a boolean.
`requiredCheckRuns` defaults to `.*`. `excludedCheckRuns` defaults to
`^(dispatch / .*|stop-fix|codecov/.*)$`, matching Fullsend's GitHub API job names
such as `dispatch / Review`, `dispatch / Fix` and `stop-fix`, plus Codecov coverage
checks such as `codecov/patch` and `codecov/project`. Codecov checks can remain
pending after deployment CI completes. Excluded checks cannot
block success or cause failure and are omitted from failure diagnostics. At
least one non-excluded required check must still exist; a response containing only excluded checks
does not pass. The complete-response and non-excluded CI requirements remain.
The same exclusion is used by the legacy production `github-ci-gate` and
staging `wait-for-ci`; keep these policies aligned when changing job names.

This only changes Kargo gating. Fullsend workflows and Codecov checks still run, and GitHub branch
protection requirements are not modified. New Promotions use the updated task;
already-running Promotions retain their expanded steps and are not rewritten.

An enabled Prow gate requires a nonempty `requiredProwChecks` regex. Each selector
must match at least one non-excluded check. A regex
with alternatives does not prove that every alternative exists; prefer a reliable
aggregate suite when every constituent test is required.

### Choosing readiness targets

One call checks the whole configured group:

```yaml
- task:
    name: verify-argocd-deployment
  as: verify-deployment
  vars:
    - name: mergeConfirmed
      value: ${{ outputs['merge::result']?.mergeConfirmed ?? '' }}
    - name: commitSHA
      value: ${{ outputs['merge::result']?.mergeCommitSHA ?? '' }}
    - name: component
      value: ${{ vars.component }}
    - name: clusters
      value: stone-stg-rh01|stone-stage-p01
```

Cluster names are literal, unique, pipe-separated values: no regex, spaces or
empty entries. The supported group size is 1–15 clusters. Expected Application
names are `<component>-<cluster>`. The naming contract is:

```text
Freight origin (Warehouse name) = component = Argo CD Application prefix
```

Declare `component` once in the Stage as `${{ ctx.targetFreight.origin.name }}`
and forward `${{ vars.component }}` to publication and readiness. This is the
Warehouse name, not the generated Freight ID or alias. A mismatched Application
name cannot pass readiness. Repository directory names may differ; keep those
paths in the component preparation task.

The default reader secret is `argocd-app-reader-token-staging`. Production callers
must pass their appropriate `tokenSecret`; Operator Ring 2 uses
`argocd-app-reader-token`. The default Application namespace is
`argocd-infra-deployments`.

### Waiting for the weekly promotion window

Opt in by adding this task immediately before PR publication, and add it
again with a different alias immediately before automatic merge if CI can
finish after the window closes.

```yaml
- task:
    name: wait-for-promotion-window
  as: wait-for-publish-window
```

The window closes Friday at 15:00 Boston time (`America/New_York`) and reopens
Monday at 09:00 Israel time (`Asia/Jerusalem`). During the freeze the task
keeps the Promotion running and reevaluates the schedule every 10 minutes.
The same Promotion resumes on the first poll after reopening. Each boundary
follows its own timezone's daylight saving rules.

This checks the window when Kargo reaches the task. An operation that has
already started can continue across the cutoff. Manual GitHub merges of
already-open PRs are controlled by GitHub's merge rules.

## Task contracts

Every task publishes its completion fields in a step named `result`.

| Task | Required inputs | Result fields |
|---|---|---|
| [publish-promotion-pr](publish-promotion-pr.yaml) | `srcPath`, `component`, `targetRing` or `environment`, `prepared`, `baseCommitSHA`, `mergeMode`, `skipProwChecks` | `published`, `promotionAsNoOp`, `baseCommitSHA`, `headCommitSHA`, `prNumber`, `prURL`, `prBranch` |
| [verify-promotion-ci](verify-promotion-ci.yaml) | `published`, `commitSHA`, `promotionAsNoOp`, `skipProwChecks`; `requiredProwChecks` when enabled | `passed`, `checkedSHA`, `promotionAsNoOp` |
| [merge-promotion-pr](merge-promotion-pr.yaml) | `passed`, `checkedSHA`, `headCommitSHA`, `baseCommitSHA`, `prNumber`, `promotionAsNoOp`,  `mergeMode`, `sourceBranch` (required when using environment) | `mergeConfirmed`, `mergeCommitSHA`, `promotionAsNoOp` |
| [verify-argocd-deployment](verify-argocd-deployment.yaml) | `mergeConfirmed`, `commitSHA`, `component`, `clusters` | `deploymentVerified`, `commitSHA`, `appDetails` |

Keep these rules when extending or generating configuration:

- Success flags use the string `"yes"`. No-op uses `"yes"` or `"no"`; merge mode uses `auto` or `manual`.
- Pass the original deployment base as `baseCommitSHA`. For worktree edits, this is the initial clone's commit.
  For API-prepared commits, pass the pinned parent as `baseCommitSHA`, the commit SHA as `preSignedCommitSHA`,
  and the Stage's exact checkout result as `preSignedCheckoutSHA`. A validated plan with zero changes can set
  `preparationNoOp: 'yes'` and omit both signed SHAs. Pass the published head to CI and the checked SHA to merge.
  API-prepared commits require a verified signature by default. Only Kyverno Rings 0 and 1 can set
  `requirePreparedSignature: 'no'`. They still must use the exact prepared SHA and pinned parent.
- Inside a task, use `status('local-step')` and `task.outputs['local-step']`.
- Across tasks, use `outputs['task-alias::result']?.field ?? ''`. Cross-task `status()` lookups do not work.
- Missing success outputs must fail the next task's validation. A failed task is never a no-op.
- An intermediate output map is not proof of completion. Read the final `result` fields.
- Optional empty defaults use `${{ '' }}` or `${{ [] }}`. A literal empty default is treated as missing during Kargo task expansion.

## What the checks guarantee

**Publication:** each project/component/ring uses one stable branch:
`<project>/<component>/<targetRing>`. After preparing one locally signed commit
from `main`, `github-push` signs it through the GitHub API on
`kargo/signing/<project>/<promotion>/<local-commit-SHA>`. Kargo synchronizes the
checkout to that App-attributed, GitHub-signed commit. Native `git-push` with
`force: true` then copies the exact signed object to the stable PR branch. The
task checks that both push outputs have the same SHA before opening the PR.

The signing ref avoids using the old PR branch as the API replay base, which
could recreate intervening main commits. Including the original local SHA gives
a rebuilt commit a different signing ref, even within the same Promotion.
Signing branches have no PRs and are retained for retries; remove them manually
only after their Promotions are terminal and will not be retried. The stable
branch retains the signed commit. No automatic PR or branch cleanup is performed.

Native `git-open-pr` opens or reuses the PR using
Kargo's configured Git credentials. It allows up to three errors within five
minutes before trying recovery. Successful native publication needs no fallback API lookup.

Only after native publication fails, a repository-credential-backed lookup checks for an
open PR on that branch with the exact pushed SHA, expected repository and `main`
base. Recovery polls every two minutes for up to five minutes. Empty, stale or
ambiguous results never permit CI or merge. `continueOnError` applies only to the
native opener so verified recovery can succeed; an explicit failure step prevents
unrecovered publication errors from being silently accepted.

A new Promotion for the same Freight updates the existing PR. CI checks the
newly pushed SHA; an earlier passing result cannot approve a different head.

Kargo serializes Promotions within a Stage. Each branch must belong to exactly
one Stage: do not configure two Stages with the same project/component/ring or
push to these branches manually. If PR creation is skipped because the change
may already exist, two HTTP reads verify exact Git-tree equality before accepting
it as a no-op.

Existing PRs on the older `<project>/promotions/<promotion>` branches are not
adopted or closed automatically. The first promotion after this change starts the
stable branch; later promotions reuse its open PR. Review and close obsolete
per-Promotion PRs separately so they are not accidentally merged. A closed PR is not reopened;
new changes can create a new PR on the same branch.

**CI and merge:** required checks must pass for the published head SHA. Automatic
mode uses native `git-merge-pr`; manual mode uses native `git-wait-for-pr`. HTTP
checks verify the PR's head, source branch, repositories, base branch and resulting merge SHA.
The merge task defaults `sourceBranch` from the Stage's `component` and `targetRing`
variables, matching the publisher's stable branch; no extra API call is needed. However, this can be
overridden with the `prBranch` output from the `publish-promotion-pr` task. Stages using `environment`
must pass `sourceBranch: ${{ outputs['publish::result']?.prBranch ?? '' }}`. Missing or
pending CI results wait; failed results block completion.
Kargo waits for any required Prow contexts before reading GitHub check runs.
It accepts up to three pages of 100, with consistent totals and IDs and passing
selected checks for the published SHA. For multi-page results, Kargo rechecks
earlier pages after the final page. A changed total, ID, head SHA, or selected
check result fails the gate. GitHub's single-page limit of 100 still applies to Prow
statuses.

**Prow failures:** A required Prow context in `failure` or `error` fails the
Promotion when the gate next polls GitHub. Pending or missing required statuses
can wait up to 2h40m. The shared gate polls every 15 minutes by default
(`prowPollInterval`). The legacy gates keep their existing polling intervals.

After resolving the CI failure, start a fresh Kargo Promotion. A later Prow
success does not automatically restart a failed Promotion. Existing
Promotions retain the steps captured at creation. The shared gate also rejects
authentication failures, missing API resources and truncated status responses.

**Readiness:** every configured Application must appear in the same complete
response and be Healthy, Synced, at the expected revision, and not deleting or
running an operation. Reconciliation must be newer than the fixed readiness-start
boundary. Operation history, when present, must be successful and older than that
reconciliation. An Application without operation history can pass.

**No-op:** no Git changes means no new PR or CI run. Rings with readiness still
verify the captured target revision. Existing `noOpRing0/1/2` Freight annotations
are retained, but later tasks use fresh publication outputs instead of cached
Freight metadata.

Operator migration intentionally adopts these stricter checks and shared tasks.
It preserves sources, ring targets and policies, but is not behavior-identical to
the legacy flow: no-ops now undergo readiness and every configured target is required.

## Promotion PR descriptions

Preparation tasks may return `prSummary`, `prChanges`, and `prCompareURL` alongside
`prepared`. The publisher also accepts an optional `prChangelog` Markdown string.
Each change row has `kind`, `previous`, `proposed`, and `path`.
The Stage forwards these optional values to the publisher. Install the Kargo
GitHub App on the repository that receives the promotion PR. See
[production repository credentials](../../platform/credentials/README.md#redhat-appstudio-repository-credentials).

The publisher shows configuration changes and a short merge/Prow policy sentence.
Promotion identifiers are collapsed under Promotion details. Keep `prSummary`
short; use a Markdown list when describing several artifacts.
Previous values come from Git, not the running deployment. Comparison links are
only produced for recognized manifest repositories with old and new 40-character
hexadecimal refs; they are not proof of image provenance.

After publication, Kargo checks the PR repository, branches and pushed commit.
If an open PR authored by `konflux-kargo-bot[bot]` has a stale body, Kargo
replaces it with the current Freight description and keeps its Kargo UI link.
Unchanged descriptions, closed PRs, changed heads and other authors skip the
update. Kargo retries transient refresh errors for up to five minutes. The
description refresh is best-effort. Publication, CI, merge and rollout
verification still determine the promotion outcome.
GitHub's description API has no expected-head precondition. Kargo checks the
response head against the pushed commit after updating the body.

### Reusable source commit changelog

`github-commit-changelog` accepts a `sources` list with up to three entries.
Each entry supplies a `title`, a GitHub `repository` in `owner/repository`
form, and the source revisions `previousSHA` and `proposedSHA`. The promotion
preparation task can assemble this list once for every ring. The changelog task
returns the complete Markdown section as `result.markdown`.

```yaml
- task:
    name: github-commit-changelog
  as: changelog
  vars:
    - name: sources
      value: ${{ outputs['promote::result']?.changelogSources ?? [] }}
# Add to the existing publish-promotion-pr task's vars:
# - name: prChangelog
#   value: ${{ outputs['changelog::result']?.markdown ?? '' }}
```

The task uses GitHub's compare API through Kargo's native `http` step. Kargo
uses a matching Git credential for the source repository when configured.
MintMaker and Image RBAC Proxy use the existing `konflux-ci` credential. When
that credential matches a source repository, its GitHub App installation needs
access to the repository with Contents read. This applies to public repositories
such as `konflux-ci/image-rbac-proxy` as well. Without a matching credential, the
request is anonymous and subject to GitHub's public API rate limit.

The task makes one comparison request per changed, valid pair, with a one-minute
retry budget for transport errors. It shows the first 20 commits in chronological
order, with linked SHAs and subjects capped at 160 characters. Larger ranges
include a comparison link and a truncation notice. These are **source commits**,
not a deduplicated list of merged PRs or generated release notes.

Only full lowercase 40-character source SHAs are accepted. Unknown baselines,
version tags, digests, API failures and unsupported responses produce an explicit
"unavailable" note and do not approve or block CI or promotion. Equal SHAs skip
the API request. Rollbacks and diverged histories link to the net file diff.
Source ranges do not attest image provenance.
Commit subjects are rendered as bounded inline code, so source Markdown and
mentions do not become active formatting. The HTTP runner's 2 MiB response limit
also applies; unusually large comparisons can yield the unavailable fallback.

MintMaker Rings 0–4 are the first callers. Other components opt in by supplying
their own verified source repository and old/new revisions; no image-name-to-
repository guessing is performed.

## Limits and troubleshooting

| Symptom or concern | Meaning / action |
|---|---|
| Readiness response exceeds 2 MiB | The HTTP request lists the namespace; cluster filtering happens locally. Kargo rejects oversized responses. Labels are not required, and this size limit remains unresolved. |
| Readiness times out while Applications look healthy | Check exact revision, reconciliation timestamp, active operation and every expected name. A later `main` commit can prevent exact-revision matching even if component content is unchanged. |
| Timeout message lacks per-Application detail | `appDetails` is produced only on successful HTTP completion. Inspect Applications directly for a failed or pending check. |
| Missing Application | The entire group waits; an incomplete or paginated response cannot approve readiness. |
| GitHub rate limiting | HTTP CI/identity calls resolve installation tokens with `repoCredentials()`, as do native Git operations through credential discovery. Task reuse alone does not reduce request volume. |
| Merge fails on a transient API error | Native Kargo v1.11.3 merge errors can be terminal. A retry budget does not make every provider failure retryable. |
| Branch changes during merge | Native merge lacks an atomic expected-head precondition. The final identity check can detect a mismatch but cannot undo an already completed merge. |
| Repeating a promotion | An open PR on the stable branch is reused. The branch is replaced and CI checks the new head. A retry that resumes after publication keeps its captured head and fails the merge identity check if the branch has changed. |

GitHub check-runs polling defaults to two minutes, with up to 2h30m.
Prow polling defaults to 15 minutes, with up to 2h40m. Automatic merge and
PR identity checks use two-minute polling and two-hour budgets; the manual merge
waiter uses five-minute polling and a seven-day budget. Readiness has a 45-minute
retry budget. These are not strict wall-clock deadlines.

HTTP rate-limit responses remain pending; polling does not follow exact
`Retry-After` times or implement a global limiter. Seventy concurrent CI waiters at
two-minute intervals can issue about 2,100 requests/hour for one active phase.
Measure credential usage, namespace response size and branch retention before
scaling to more components. Readiness uses the local Kubernetes API and consumes
no GitHub quota; it does not request an Argo CD sync.

## Validation and rollback

Render the playground and `kargo-konflux-core` projects and all four root overlays
with `kustomize build`, then lint changed YAML. Rendering alone does not prove
runtime expressions or GitHub/Argo CD integration. Temporary expression checks are
used during development; no test files are included in this PR.

Live end-to-end validation remains required, including the Operator production
ring. Existing in-flight Promotions retain their generated steps; inspect a new
Promotion when validating changed Stage configuration.

To roll back, restore the migrated Stage and preparation files first. Remove the
new shared tasks only after no callers reference them. Legacy CI/readiness tasks
remain available for components that have not migrated.

## Directory setup and legacy tasks

This directory is a Kustomize Component. Include it in a project's
`kustomization.yaml` to make its shared PromotionTasks available:

```yaml
components:
  - ../../shared/promotion-tasks
```

Keep component-specific preparation tasks in their component directories. Shared
tasks belong here when they can be reused across projects through explicit inputs.

These legacy tasks remain available for components that have not migrated:

| Task | Purpose |
|---|---|
| `github-ci-gate` | Wait for configured GitHub Actions and Prow checks. |
| `wait-for-infra-deployments-argocd-sync` | Check the expected Argo CD revision and Application health. |

Native Git operations require configured Kargo Git credentials. HTTP GitHub calls
use `repoCredentials(repositoryURL, 'git').Password` for the target repository. Argo CD
readiness uses the appropriate Kubernetes API reader token, such as
`argocd-app-reader-token-staging`; production callers select their reader explicitly.
See the shared secret configuration and each task's variables for deployment details.
