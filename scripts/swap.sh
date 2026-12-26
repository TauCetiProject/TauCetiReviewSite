#!/usr/bin/env bash
# Swap for the jobs of the extraction (.github/workflows/dataset.yml), whose memory outgrows the runner's 15.6 GB: a
# part, and the merge, which holds every part. A swap file on each of the runner's filesystems, up to CAP GB (default
# 80), leaving 6 GB on a separate /mnt disk and RESERVE GB (default 12) on the root disk for what the job writes; less
# than 8 GB to spare gets none. On today's runners /mnt is a directory of the root disk, which then gets one file. A
# file that cannot be turned on stops the job: the extraction does not start without it, with the file taking the
# disk's room. As TauCetiProject/TauCetiBridges' scripts/swap.sh, which it came from.
#
#   scripts/swap.sh [RESERVE [CAP]]
set -eu
keep=${1:-12}; cap=${2:-80}
n=0; seen=; root=$(df --output=source / | tail -1)
for where in /mnt /; do
  [ -d "$where" ] || continue
  fs=$(df --output=source "$where" | tail -1)
  case " $seen " in *" $fs "*) continue;; esac   # /mnt can be a directory of the root disk
  seen="$seen $fs"
  room=$(df --output=avail -BG "$where" | tail -1 | tr -dc 0-9)
  reserve=6; [ "$fs" = "$root" ] && reserve=$keep
  size=$(( ${room:-0} - reserve )); [ "$size" -gt "$cap" ] && size=$cap
  [ "$size" -ge 8 ] || { echo "only ${room}G free on $where ($fs): no swap there"; continue; }
  file="${where%/}/extract-$n.swap"
  sudo fallocate -l "${size}G" "$file" || sudo dd if=/dev/zero of="$file" bs=1M count=$((size * 1024)) status=none
  # shellcheck disable=SC2015 # any of the three failing is the error
  sudo chmod 600 "$file" && sudo mkswap -q "$file" && sudo swapon "$file" \
    || { echo "::error::the swap file $file could not be turned on"; exit 1; }
  n=$((n + 1)); echo "swap: ${size}G on $where ($fs)"
done
[ "$n" -gt 0 ] || echo "::warning::no room for swap on either disk: none added"
# Lean maps every olean it imports, and a part imports over 11,000 modules (three files each under the module
# system). At 262144 mappings, part 3 of the Follow run of 2026-12-26 15:17 (11,364 modules) died on import with
# `INTERNAL PANIC: out of memory` although it had 16 GB of swap free: past the limit mmap fails, and so does malloc.
sudo sysctl -q -w vm.max_map_count=2097152 || true
sysctl vm.max_map_count
free -h | sed -n 1,3p; df -h / /mnt 2>/dev/null | tail -n +2
