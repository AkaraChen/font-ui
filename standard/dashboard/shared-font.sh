#!/usr/bin/env bash
# Keep the Dashboard entry point and build the same language and display
# rules as the counter from this checkout, without fetching a second tree.
set -euo pipefail
cd "$(dirname "$0")/../.."
exec bash standard/build.sh
