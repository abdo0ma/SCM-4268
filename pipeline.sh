#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p evidence
exec > >(tee evidence/pipeline.log) 2>&1
rev=$(git rev-parse HEAD)
echo "SCM-4268 | $(date -u) | $rev"
work=$(mktemp -d)
export TAG="v1-${rev:0:12}" HTTP_PORT=18068
export COMPOSE_PROJECT_NAME="tickets4268-$$"
forward=""
containers=""
cleanup() {
  if [[ -n $forward ]]; then kill "$forward" || true; fi
  if [[ -n $containers ]]; then docker compose down || true; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
git archive "$rev" | tar -x -C "$work"
cd "$work"
source ./run-stages.sh
