#!/usr/bin/env bash
# Compile the Elm app into the directory GitHub Pages publishes.
set -euo pipefail
cd "$(dirname "$0")"
elm make src/Main.elm --optimize --output elm.js
echo "Built elm.js"
