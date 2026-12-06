#!/usr/bin/env bash
# Build the Hugging Face Space repository content: one history-free commit of a git ref holding
# only the Docker build context, with deploy/hf-space/README.md as the README (the Space reads
# its settings from that front matter).
#
#   bash deploy/hf-space/make_snapshot.sh v1.0.0 ../glucoguard-space
#   cd ../glucoguard-space
#   git remote add space https://huggingface.co/spaces/<user>/glucoguard-ai
#   git push --force space main
#
# Only committed files of REF are used (git archive), filtered to what the image needs (the
# .dockerignore whitelist): no .env, datasets, model binaries, figures or test fixtures. The Hub
# refuses binary files pushed without Xet / LFS, so the script stops if one is left. A fresh
# history keeps the repository's earlier commits off the Space.
# Research prototype - not for clinical diagnosis. See documentation/deployment.md.
set -euo pipefail

ref="${1:?usage: make_snapshot.sh <ref> <empty target dir>}"
target="${2:?usage: make_snapshot.sh <ref> <empty target dir>}"
root="$(git rev-parse --show-toplevel)"

if [ -e "$target" ] && [ -n "$(ls -A "$target" 2>/dev/null)" ]; then
  echo "target $target exists and is not empty" >&2
  exit 1
fi
mkdir -p "$target"
staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT

git -C "$root" archive --format=tar "$ref" | tar -xf - -C "$staging"

# the Docker build context (keep in step with .dockerignore)
keep=(
  Dockerfile .dockerignore .gitattributes LICENSE
  backend modules shared configs
  scripts/fetch_models.py deploy/docker/entrypoint.sh
  requirements-runtime.txt requirements-lock.txt
  frontend documentation/references.md
  reports/evaluation/dashboard
)
for path in "${keep[@]}"; do
  if [ -e "$staging/$path" ]; then
    mkdir -p "$target/$(dirname "$path")"
    cp -R "$staging/$path" "$target/$path"
  fi
done
(cd "$staging" && find models -name metadata.json -o -name xai_background.json) |
  while read -r f; do mkdir -p "$target/$(dirname "$f")"; cp "$staging/$f" "$target/$f"; done
(cd "$staging" && find reports/xai -name global_importance.json) |
  while read -r f; do mkdir -p "$target/$(dirname "$f")"; cp "$staging/$f" "$target/$f"; done
# excluded inside the whitelisted folders, as in .dockerignore
rm -rf "$target/frontend/e2e" "$target/frontend/test-results" "$target/frontend/playwright-report"
find "$target" \( -name __pycache__ -o -name '*.pyc' -o -name '.env' -o -name '.env.*' \) \
  -exec rm -rf {} +
cp "$staging/deploy/hf-space/README.md" "$target/README.md"

commit="$(git -C "$root" rev-parse --short "$ref^{commit}")"
cd "$target"
git init -q -b main
git config core.autocrlf false # files are LF (.gitattributes)
git add -A
git -c user.name="GlucoGuard release" -c user.email="release@invalid" \
  commit -q -m "GlucoGuard AI ${ref} (${commit})"
empty_tree="$(git hash-object -t tree /dev/null)"
binary="$(git diff --numstat "$empty_tree" HEAD | awk '$1 == "-" { print $3 }')"
if [ -n "$binary" ]; then
  echo "binary files in the snapshot (the Hub needs Xet / LFS for these):" >&2
  echo "$binary" >&2
  exit 1
fi
echo "snapshot of ${ref} (${commit}) in ${target}: $(git ls-files | wc -l) files," \
  "$(du -sk --exclude=.git . | cut -f1) KiB, no binary files"
