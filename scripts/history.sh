#!/usr/bin/env bash
set -euo pipefail
repo="$GITHUB_REPOSITORY"
ids=$(gh api "repos/$repo/actions/artifacts?name=monitor-history&per_page=100" |
  jq -r --arg branch "$DEFAULT_BRANCH" '.artifacts | sort_by(.created_at) | reverse[] |
    select(.expired == false and .workflow_run.head_branch == $branch and
      .workflow_run.head_repository_id == .workflow_run.repository_id) | .workflow_run.id')
for id in $ids; do
  trusted=$(gh api "repos/$repo/actions/runs/$id" --jq '.path == ".github/workflows/monitor.yml" and (.event == "schedule" or .event == "workflow_dispatch")')
  if [[ "$trusted" == true ]]; then
    gh run download "$id" --repo "$repo" -n monitor-history -D history
    test -s history/history.json
    exit 0
  fi
done
echo 'No previous snapshot. Starting a new report series.'
