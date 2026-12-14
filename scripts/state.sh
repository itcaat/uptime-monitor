#!/usr/bin/env bash
set -euo pipefail
# Distinguish an absent branch from an authentication or network failure.
ref=$(git ls-remote --heads origin refs/heads/state)
if [[ -n "$ref" ]]; then
  git fetch --no-tags origin refs/heads/state
  git worktree add --detach data FETCH_HEAD
  [[ -f data/state.json && ! -L data/state.json ]] || { echo 'Missing or invalid state.json'; exit 2; }
else
  git worktree add --detach --no-checkout data HEAD
  # Use an empty index even on Git versions without worktree --orphan.
  git -C data symbolic-ref HEAD refs/heads/initial-monitor-state
  git -C data read-tree --empty
fi
