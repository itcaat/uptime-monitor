#!/usr/bin/env bash
set -euo pipefail
cd data
git add -- state.json
git -c user.name='Uptime Monitor' -c user.email='monitor@users.noreply.github.com' commit -m 'Update monitor state'
git push origin HEAD:refs/heads/state
