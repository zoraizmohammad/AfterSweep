#!/usr/bin/env bash
# Prepare Vercel Build Output API v3 locally. Publishing is a separate step.
set -euo pipefail
cd -P "$(dirname "$0")"
files=(index.html demo.js style.css mark.svg engineering.js engineering.css
       tools.js tools.css sandbox.js evaluation.js evaluation.css data.json)

[[ -d public && ! -L public ]] || { echo 'Expected a real public directory.' >&2; exit 1; }
shopt -s nullglob dotglob
entries=(public/*)
if (( ${#entries[@]} != ${#files[@]} )); then
    echo 'Unexpected public asset count. Review the deployment manifest.' >&2
    exit 1
fi
for file in "${files[@]}"; do
    if [[ ! -f public/$file || -L public/$file || ! -s public/$file ]]; then
        echo "Missing, empty or unsafe public asset: $file" >&2
        exit 1
    fi
done

stage=$(mktemp -d /tmp/aftersweep-static.XXXXXXXX)
output="$stage/.vercel/output"
mkdir -p "$output/static"
printf '%s\n' '{"version":3}' > "$output/config.json"
for file in "${files[@]}"; do
    cat "public/$file" > "$output/static/$file"
done
(cd "$stage" && pwd -P)
