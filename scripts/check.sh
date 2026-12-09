#!/usr/bin/env bash
# Run the same checks as CI on your own machine before pushing.
# Usage: ./scripts/check.sh   (from the repo root; needs the backend venv and node_modules)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "== backend: ruff + pytest"
( cd "$ROOT/backend" && ruff check app tests scripts && LLM_PROVIDER=mock pytest -q -p no:warnings )

echo "== frontend: lint + build + tests"
( cd "$ROOT/frontend" && npm run lint && npm run build && npm test )

if command -v terraform >/dev/null; then
  echo "== terraform: fmt + validate"
  ( cd "$ROOT/infra/terraform/gcp" && terraform fmt -check -recursive && terraform init -backend=false -input=false >/dev/null && terraform validate )
else
  echo "== terraform not installed: skipped"
fi
echo "All checks passed."
