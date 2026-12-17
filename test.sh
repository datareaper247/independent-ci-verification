#!/bin/sh
set -eu
tmp=$(mktemp -d)
dir="$tmp/site"
mkdir "$dir"
trap 'rm -rf "$tmp"' EXIT
cp index.html "$dir/"
digest=$(shasum -a 256 index.html | cut -d' ' -f1)
node verify.mjs "$dir" "$digest"
touch "$dir/unexpected"
if node verify.mjs "$dir" "$digest" >"$dir.log" 2>&1; then
  exit 1
fi
grep -q 'unexpected artifact contents' "$dir.log"
rm "$dir.log"
echo "Rejected extra file."
