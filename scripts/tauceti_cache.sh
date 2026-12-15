#!/usr/bin/env bash
# Tau Ceti's outputs from its public Lake cache, for the jobs of the extraction (.github/workflows/dataset.yml), or the
# job fails. Tau Ceti's scripts/lake-cache-get.sh fetches them into LAKE_CACHE_DIR, retrying what failed and waiting
# out Cloudflare's challenge (HTTP 403 "Just a moment...", which cache.taucetiproject.org's front answers bursts of
# fetches with); but when it ends unclean it discards the cache and has the job build Tau Ceti from source, days of
# work for a runner. Here an unclean fetch is tried again, three times in all, waiting longer each time, and then the
# job fails. SEED, when given, is a cache fetched already (the job `cache` of dataset.yml): it is linked into
# LAKE_CACHE_DIR before each attempt, so that Lake fetches only what it lacks, and what lake-cache-get.sh discards
# is not lost.
#
#   [SEED=<dir>] scripts/tauceti_cache.sh <Tau Ceti checkout>
set -u
dir=$1
: "${LAKE_CACHE_DIR:?LAKE_CACHE_DIR is where Lake keeps the cache}"
log="${RUNNER_TEMP:-/tmp}/tauceti-cache.log"
for attempt in 1 2 3; do
  if [ -n "${SEED:-}" ] && [ -d "$SEED" ]; then
    mkdir -p "$LAKE_CACHE_DIR" && cp -aln "$SEED/." "$LAKE_CACHE_DIR/"
  fi
  env_file=$(mktemp)
  # lake-cache-get.sh turns Lake's cache off for the rest of the job (in GITHUB_ENV) when it ends unclean: not here
  ( cd "$dir" && GITHUB_ENV="$env_file" bash scripts/lake-cache-get.sh . ) > "$log" 2>&1
  rc=$?
  tail -n 15 "$log"
  if [ "$rc" = 0 ] && grep -q 'verified artifacts available' "$log" && ! grep -q 'LAKE_ARTIFACT_CACHE=false' "$env_file"; then
    rm -f "$env_file"
    exit 0
  fi
  rm -f "$env_file"
  [ "$attempt" = 3 ] && break
  echo "::warning::Tau Ceti's cache, attempt $attempt: not clean; trying again in $((attempt * 120)) s"
  sleep $((attempt * 120))
done
echo "::error::Tau Ceti's outputs could not be had from its public cache (cache.taucetiproject.org) in three attempts: not building Tau Ceti from source"
exit 1
