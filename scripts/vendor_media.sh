#!/usr/bin/env bash
# Download the Higgsfield renders used in README.md into assets/higgsfield/
# and rewrite README links to the local copies.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p assets/higgsfield
CDN="https://d8j0ntlcm91z4.cloudfront.net/user_33EcPStU2KfaxLx3yJsepSmJQhj"
declare -A M=(
  [hero.png]="hf_20261218_161402_c0c95711-2f60-4e74-90f2-e0aadf36da56.png"
  [seedling-loop.gif]="hf_20261218_161404_9069e26c-31f1-4380-8bd3-81c8b6d2f209.gif"
  [blueprint.png]="hf_20261218_161403_6fed6740-cc44-496d-a4b1-ee8c9e0f725d.png"
  [astra-core.png]="hf_20261218_161404_bde4bae5-0388-455e-ae22-957a7ca20ddc.png"
  [hud-loop.gif]="hf_20261218_161403_e050307e-b293-45ec-8e5f-63eb50499711.gif"
  [logo-render.png]="hf_20261218_161821_6e6cb375-3fcd-4ce4-8364-9dd1b6bd8965.png"
)
for local in "${!M[@]}"; do
  remote="${M[$local]}"
  curl -fsSL "$CDN/$remote" -o "assets/higgsfield/$local"
  for f in README.md README.ru.md; do sed -i.bak "s#$CDN/$remote#assets/higgsfield/$local#g" "$f"; done
  echo "✓ $local"
done
rm -f README.md.bak README.ru.md.bak
