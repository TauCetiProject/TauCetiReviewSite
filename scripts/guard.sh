#!/usr/bin/env bash
# Runs a command with its memory kept below the runner's, so that the runner's own agent goes on answering GitHub
# (.github/workflows/dataset.yml: a part of the extraction, and the merge). When the extraction ran on one runner,
# its memory and swap full, runs ended with `The hosted runner lost communication with the server` and no log
# (Follow runs 49269305441 and 49345718352, 2026-12-14). The command and what it starts go into a cgroup whose
# memory.high is the runner's memory less HEADROOM MB (default 4096): above it the kernel reclaims the command's
# pages, to the swap of scripts/swap.sh, and slows the command, instead of squeezing everything else. It is also
# what the kernel kills first should memory run out. Without a cgroup (no cgroup v2, no sudo) the command runs as
# before, with a warning. As TauCetiProject/TauCetiBridges' scripts/guard.sh, which it came from.
#
#   scripts/guard.sh [HEADROOM] -- command...
#   scripts/guard.sh --peaks        the most memory and swap each guarded command had (its cgroup's peaks)
set -u
if [ "${1:-}" = "--peaks" ]; then
  for cg in /sys/fs/cgroup/guard-*; do
    [ -d "$cg" ] || continue
    for f in memory.peak memory.swap.peak; do
      [ -r "$cg/$f" ] && echo "$(basename "$cg") $f: $(( $(cat "$cg/$f") / 1048576 )) MB"
    done
  done
  exit 0
fi
headroom=4096
if [ "${1:-}" != "--" ]; then headroom=$1; shift; fi
shift
total=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
high=$(( total - headroom ))
cg=/sys/fs/cgroup/guard-$$
if [ "$high" -gt 1024 ] && sudo mkdir "$cg" 2>/dev/null \
    && echo "${high}M" | sudo tee "$cg/memory.high" > /dev/null \
    && echo $$ | sudo tee "$cg/cgroup.procs" > /dev/null; then
  echo "guard: memory.high ${high} MB of the runner's ${total} MB ($cg)"
else
  echo "::warning::guard: no memory limit could be set (cgroup $cg): the command runs without one"
fi
echo 800 > /proc/self/oom_score_adj 2>/dev/null || true
exec "$@"
