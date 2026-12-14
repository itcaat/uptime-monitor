#!/usr/bin/env bash
# Exercise the CLI and real Git persistence in a temporary local repository.
set -euo pipefail
root=$PWD
tmp=$(mktemp -d)
git init -q --bare "$tmp/origin"
git init -q -b main "$tmp/seed"
cd "$tmp/seed"
git remote add origin "$tmp/origin"
git -c user.email=test@example.com -c user.name=test commit -qm init --allow-empty
git push -q origin main
cd "$tmp"
python -m http.server 18743 --bind 127.0.0.1 --directory "$tmp" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:18743/ >/dev/null
for i in 1 2 3 4 5 6; do
  git clone -qb main "$tmp/origin" "$tmp/run$i"
  cd "$tmp/run$i"
  cp -r "$root/scripts" .
  bash scripts/state.sh
  echo 'checks: [{id: test, type: http, url: "http://127.0.0.1:18743/health"}]' > config.yaml
  if [[ $i == 5 ]]; then echo ok > "$tmp/health"; fi
  code=0
  python "$root/monitor.py" --persist > output || code=$?
  cat output
  if [[ $i == 3 ]]; then
    test "$code" = 1
    grep -q '^test DOWN ' output
  else
    test "$code" = 0
    if [[ $i == 5 ]]; then grep -q '^test UP ' output
    else ! grep -Eq '^test (UP|DOWN) ' output || exit 1; fi
  fi
done
test "$(git --git-dir="$tmp/origin" rev-list --count state)" = 4
