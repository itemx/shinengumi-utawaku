#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

PREFIX='song_meta 未補完'
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

gh issue list --state open --limit 100 --json number,title,body \
  -q ".[] | select(.title | startswith(\"$PREFIX\")) | .body" > "$TMP/open.md"

open_numbers=$(gh issue list --state open --limit 100 --json number,title \
  -q ".[] | select(.title | startswith(\"$PREFIX\")) | .number")

python scripts/build_song_meta.py --report "$TMP/all.md" > /dev/null
if [ ! -s "$TMP/all.md" ]; then
  for n in $open_numbers; do
    gh issue close "$n" --comment '全曲補完済み 🎉'
  done
  echo "未補完なし"
  exit 0
fi

python scripts/build_song_meta.py --report "$TMP/new.md" --exclude "$TMP/open.md"
if [ ! -s "$TMP/new.md" ]; then
  echo "未補完はあるが、すべて既存 issue に掲載済み"
  exit 0
fi

gh issue create --title "$PREFIX ($(date -u +%Y-%m-%d))" --body-file "$TMP/new.md"
