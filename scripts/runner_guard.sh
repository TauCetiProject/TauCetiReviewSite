#!/usr/bin/env bash
# What our server's runner starts before any job: its ACTIONS_RUNNER_HOOK_JOB_STARTED names a copy of this file, kept
# where no job can write. It lets a job go on only when it is this repository's, of its main, started on schedule or by
# hand, and of a workflow that extracts a dataset. This repository is public, and a pull request from a fork runs its
# own version of the workflows, which can ask for any runner by its label.
#
# GitHub says that a job whose hook fails does not run; it does not say what becomes of steps with `if: always()`. So the
# runner is stopped too, by its processes (RUNNER_GUARD_KILL=0: it only fails, for the test).
set -u
refuse() {
  echo "::error::runner guard: $1: this runner takes no such job, and stops"
  if [ "${RUNNER_GUARD_KILL:-1}" = 1 ]; then
    pid=$PPID
    while [ "$pid" -gt 1 ]; do
      name=$(cat "/proc/$pid/comm" 2>/dev/null || true); up=$(awk '/^PPid/ {print $2}' "/proc/$pid/status" 2>/dev/null || echo 1)
      case "$name" in Runner.*) kill -KILL "$pid" ;; esac
      pid=$up
    done
  fi
  exit 1
}
repo=TauCetiProject/TauCetiReviewSite
[ "${GITHUB_REPOSITORY:-}" = "$repo" ] || refuse "a job of ${GITHUB_REPOSITORY:-no repository}"
[ "${GITHUB_REF:-}" = refs/heads/main ] || refuse "a job of ${GITHUB_REF:-no ref}"
case "${GITHUB_EVENT_NAME:-}" in schedule|workflow_dispatch) ;; *) refuse "a job started by ${GITHUB_EVENT_NAME:-nothing}" ;; esac
case "${GITHUB_WORKFLOW_REF:-}" in
  "$repo/.github/workflows/follow.yml@refs/heads/main"|"$repo/.github/workflows/dataset.yml@refs/heads/main") ;;
  *) refuse "a job of ${GITHUB_WORKFLOW_REF:-no workflow}" ;;
esac
echo "runner guard: ${GITHUB_WORKFLOW_REF} by ${GITHUB_EVENT_NAME}"
