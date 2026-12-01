#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || ! $1 =~ ^[1-9][0-9]*$ ]]; then
  echo "Usage: BASE=<kubearchive-url> TARGET_CONTEXT=<oc-context> CLUSTER_NAME=<cluster> bash $0 <days>" >&2
  exit 2
fi

: "${BASE:?Set BASE to the Kubearchive URL for the target cluster}"
: "${TARGET_CONTEXT:?Set TARGET_CONTEXT to the target cluster OpenShift context}"
: "${CLUSTER_NAME:?Set CLUSTER_NAME to the target cluster name}"

if [[ $BASE != https://* ]]; then
  echo 'BASE must be an HTTPS URL.' >&2
  exit 2
fi

cutoff=$(jq -nr --arg days "$1" 'now - ($days | tonumber) * 86400')
token=$(oc --context "$TARGET_CONTEXT" whoami -t)
[[ -n $token ]] || { echo 'The target context has no token.' >&2; exit 1; }

archive() {
  printf 'header = "Authorization: Bearer %s"\n' "$token" |
    curl -fsS --connect-timeout 10 --max-time 60 --config - "${BASE%/}$1"
}

report_pipelineruns() {
  local namespace=$1 pattern=$2 failed_only=$3
  local path="/apis/tekton.dev/v1/namespaces/$namespace/pipelineruns"
  local query='limit=50' page next

  while :; do
    if ! page=$(archive "$path?$query") && ! page=$(archive "$path?$query"); then
      printf 'Could not list archived PipelineRuns in %s. This report is incomplete.\n' "$namespace" >&2
      return 1
    fi
    jq -r --argjson cutoff "$cutoff" --arg pattern "$pattern" --argjson failed "$failed_only" '
      .items[]
      | .metadata.creationTimestamp as $created
      | select($created != null and ($created | .[0:19] + "Z" | fromdateiso8601) >= $cutoff)
      | select(.metadata.name | if $failed then contains($pattern) else startswith($pattern) end)
      | ([.status.conditions[]? | select(.type == "Succeeded")][0] // {}) as $condition
      | select(($failed | not) or $condition.status == "False")
      | [$created, .metadata.name, ($condition.status // "Unknown"), ($condition.reason // "-")]
      | @tsv' <<< "$page"

    next=$(jq -r '.metadata.continue // empty | @uri' <<< "$page")
    [[ -n $next ]] || break
    query="limit=50&continue=$next"
  done
}

printf 'Full-suite PipelineRuns in konflux-managed-tests (last %s days)\n' "$1"
printf 'CREATED (UTC)\tNAME\tSUCCEEDED\tREASON\n'
report_pipelineruns konflux-managed-tests "conformance-$CLUSTER_NAME-" false

printf '\nFailed on-push PipelineRuns in konflux-conformance-tests (last %s days)\n' "$1"
printf 'CREATED (UTC)\tNAME\tSUCCEEDED\tREASON\n'
report_pipelineruns konflux-conformance-tests '-on-push-' true

if [[ -n ${KARGO_CONTEXT:-} ]]; then
  analysis_ns=${ANALYSIS_NS:-konflux-managed-conformance}
  printf '\nConformance AnalysisRuns in %s (last %s days)\n' "$analysis_ns" "$1"
  printf 'CREATED (UTC)\tNAME\tPHASE\n'
  oc --context "$KARGO_CONTEXT" --request-timeout=30s -n "$analysis_ns" get analysisruns -o json |
    jq -r --argjson cutoff "$cutoff" '
      .items[]
      | select(any(.spec.metrics[]?; .name == "conformance-tests"))
      | .metadata.creationTimestamp as $created
      | select($created != null and ($created | .[0:19] + "Z" | fromdateiso8601) >= $cutoff)
      | [$created, .metadata.name, (.status.phase // "Pending")]
      | @tsv'
fi
