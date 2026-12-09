#!/usr/bin/env bash
set -eu
project_dir="$(cd "$(dirname "$0")" && pwd)"
if [[ "${1:-}" == "--force" ]]; then
  exec uv sync --project "$project_dir" --locked --reinstall-package speakrs
fi
exec uv sync --project "$project_dir" --locked
