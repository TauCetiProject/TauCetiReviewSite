#!/usr/bin/env bash
# The dataset of one Tau Ceti commit, extracted whole on one large machine: what the jobs `cache`, `roadmaps`, `part` and
# `merge` of .github/workflows/dataset.yml do on GitHub's runners, up to and without the check and the publishing, for
# its job `server`. One checkout, one fetch of the caches and one build serve every part; the parts, the same as
# there (trust-extract --only-part, cut by $EXTRACT), run side by side, and so do the roadmaps' lines; then the merge
# (--merge-parts), which takes only the parts it would have extracted itself, and all of them; then the steps after
# it. Tau Ceti is never built here: a commit whose modules are not all in its cache fails, and GitHub's runners extract it.
# It publishes nothing and needs no right to write: the dataset is $OUT/dataset.tar.gz, which the job uploads.
#
#   COMMIT=… EXTRACTOR_TAG=… EXTRACT=… OUT=<dir> [JOBS=<parts>] [CORES=32] scripts/dataset_server.sh
#
# It wants python3, git, gh (with GH_TOKEN), curl, uv and elan, in the PATH; no root and no swap. In
# RUNNER_TEMP it writes about 130 GB. JOBS is how many parts run at once: all of them, unless it says fewer.
# The machine may have other work: this runs at a low priority, gives Lake at most CORES of the cores (a part takes one), starts
# the parts only when the memory for them is there, and is what the kernel kills first should memory run out.
set -euo pipefail
: "${COMMIT:?}" "${EXTRACTOR_TAG:?}" "${EXTRACT:?}" "${OUT:?}" "${RUNNER_TEMP:?}"
here=$(cd "$(dirname "$0")/.." && pwd)
cores=${CORES:-32}
tc=$RUNNER_TEMP/TauCeti; dataset=$RUNNER_TEMP/dataset; parts_dir=$RUNNER_TEMP/parts; logs=$RUNNER_TEMP/logs
parts=$(python3 -c "import sys; w = sys.argv[1].split(); print(w[w.index('--parts') + 1])" "$EXTRACT")
jobs=${JOBS:-$parts}
mkdir -p "$OUT" "$parts_dir" "$logs"
renice -n 10 $$ > /dev/null
echo 800 > /proc/self/oom_score_adj
few=(); [ "$(nproc)" -le "$cores" ] || few=(taskset -c "0-$((cores - 1))")  # for what would take every core

# <name> <command...>: runs it, and says how long it took and the most memory one process of it had
timed() {
  local name=$1 start rc=0; shift
  start=$(date +%s)
  if [ -x /usr/bin/time ]; then /usr/bin/time -o "$logs/$name.time" -f %M "$@" || rc=$?; else "$@" || rc=$?; fi
  echo "[$name] $(($(date +%s) - start)) s, $(($(tail -1 "$logs/$name.time" 2>/dev/null || echo 0) / 1024)) MB at its peak, exit $rc"
  return "$rc"
}

# With its whole history: lake-cache-get.sh walks it back to the newest cached build, and roadmaps.py blames it.
timed clone git clone -q https://github.com/TauCetiProject/TauCeti "$tc"
git -C "$tc" checkout -q "$COMMIT"
cd "$tc"
export LAKE_CACHE_DIR=$tc/.lake/cache
for attempt in 1 2 3; do timed mathlib "${few[@]}" lake exe cache get && break; [ "$attempt" = 3 ] && exit 1; sleep $((attempt * 30)); done
timed cache "${few[@]}" bash "$here/scripts/tauceti_cache.sh" .
if ! timed unpack "${few[@]}" lake build --no-build > "$logs/unpack.log" 2>&1; then
  tail -20 "$logs/unpack.log"
  echo "::error::not every module of $COMMIT is in Tau Ceti's cache: it is not built here"
  exit 1
fi
[ -f .lake/build/lib/lean/TauCeti.olean ] || { echo "::error::no TauCeti.olean in $tc/.lake/build"; exit 1; }
: > "$RUNNER_TEMP/unbuilt.txt"  # every module is there, so none is left out
(cd "$here" && python3 scripts/extractor.py install "$EXTRACTOR_TAG" "$RUNNER_TEMP/extractor")
bin=$(find "$RUNNER_TEMP/extractor" -type f -name trust-extract | head -1)
[ -x "$bin" ] || { echo "::error::no trust-extract in release $EXTRACTOR_TAG"; exit 1; }

# A part has 5 to 8 GB of its own and 15 to 25 GB of Lean's files mapped, which the parts share.
need=$(( 40 + (jobs < parts ? jobs : parts) * 8 )); free=$(free -g | awk 'NR==2 {print $7}')
[ "$free" -ge "$need" ] || { echo "::error::$free GB of memory available, $need GB wanted for $jobs parts at once"; exit 1; }

# The roadmaps' lines need the commit alone; the examples' references, the build. Neither can stop a dataset.
( timed roadmap-lines python3 "$here/scripts/roadmaps.py" --write-lines "$RUNNER_TEMP/roadmap-lines.jsonl" --commit "$COMMIT" \
    --root TauCeti --source "$tc" --jobs 8 > "$logs/roadmap-lines.log" 2>&1 || true ) &
lines=$!
( timed examples python3 "$here/scripts/example_references.py" --source "$tc" --root TauCeti --commit "$COMMIT" \
    --out "$RUNNER_TEMP/example-references.jsonl" > "$logs/examples.log" 2>&1 || true ) &
examples=$!

# <part>: one part, in a directory of its own
extract_part() {
  # shellcheck disable=SC2086 # $EXTRACT is words
  timed "part-$1" lake env "$bin" extract $EXTRACT --out "$RUNNER_TEMP/work-$1/dataset" \
    --skip-modules-file "$RUNNER_TEMP/unbuilt.txt" --only-part "$1" --parts-out "$parts_dir/dataset-part-$1" \
    > "$logs/part-$1.log" 2>&1
}
running=0; failed=0
for k in $(seq 0 $((parts - 1))); do
  if [ "$running" -ge "$jobs" ]; then wait -n -p ended "${pids[@]}" || failed=1; unset "pids[$ended]"; running=$((running - 1)); fi
  mkdir -p "$RUNNER_TEMP/work-$k"
  extract_part "$k" & pids[$!]=$!; running=$((running + 1))
done
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
tail -n 3 "$logs"/part-*.log
[ "$failed" = 0 ] || { echo "::error::a part failed: no dataset from this machine"; exit 1; }

# shellcheck disable=SC2086 # $EXTRACT is words
timed merge "$bin" extract $EXTRACT --out "$dataset" --skip-modules-file "$RUNNER_TEMP/unbuilt.txt" --merge-parts "$parts_dir"
attributes=$(find "$RUNNER_TEMP/extractor" -type f -name attributes.py | head -1)
if [ -n "$attributes" ]; then timed attributes python3 "$attributes" --dataset "$dataset" --source .; fi
rm -rf "$parts_dir"
timed docs python3 "$here/scripts/docs_signatures.py" --dataset "$dataset" --source "$tc"
wait "$lines" "$examples"; cat "$logs/roadmap-lines.log" "$logs/examples.log"
timed roadmaps python3 "$here/scripts/roadmaps.py" --dataset "$dataset" --source "$tc" --lines "$RUNNER_TEMP/roadmap-lines.jsonl" \
  || echo "::warning::this dataset has no roadmaps: scripts/roadmaps.py failed"
if [ -s "$RUNNER_TEMP/example-references.jsonl" ]; then
  cp "$RUNNER_TEMP/example-references.jsonl" "$dataset/example-references.jsonl"
else
  echo "::warning::no references of examples were read: this dataset has none"
fi
timed pack bash "$here/scripts/pack_dataset.sh" "$dataset" "$OUT/dataset.tar.gz"
ls -l "$OUT"
