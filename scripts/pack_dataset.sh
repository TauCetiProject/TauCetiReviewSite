#!/usr/bin/env bash
# A dataset's release asset, dataset.tar.gz: gzip as before, by pigz on every core where the machine has it.
#
#   scripts/pack_dataset.sh <dataset directory> <dataset.tar.gz>
set -euo pipefail
if command -v pigz > /dev/null; then tar -cf - -C "$1" . | pigz > "$2"; else tar -czf "$2" -C "$1" .; fi
