#!/usr/bin/env bash
# The end of .github/workflows/dataset.yml, for a dataset merged on one of GitHub's runners (job `merge`) and for one
# from the server (job `publish`) alike.
#
#   scripts/publish_dataset.sh check <dataset> <library checkout> <report>    whether its signatures say what the docs say
#   scripts/publish_dataset.sh release <dataset.tar.gz> <report>              the release $TAG
#
# With COMMIT, TAG, EXISTS, DRY_RUN, EXTRACTOR_TAG and GH_TOKEN in the environment (the job's).
set -eu
case "${1:-}" in
check)
  # The safeguard set up on 2026-10-25, after a dataset printed existentials without their binders'
  # types: a dataset whose signatures differ from the docs (or print a binder without its type) is not
  # published, an issue says which, and the site stays on the last dataset that passed. A statement
  # taken from the docs is compared with its page too, which catches a misreading. A dry run opens no
  # issue: the report is in the run's summary.
  if python3 scripts/check_signatures.py --dataset "$2" --source "$3" --report "$4"; then
    exit 0
  fi
  if [ "$DRY_RUN" = "true" ]; then
    cat "$4" >> "$GITHUB_STEP_SUMMARY"
    echo "::error::the dataset's signatures differ from the docs (a dry run: no issue opened)"
    exit 1
  fi
  gh issue create -R "$GITHUB_REPOSITORY" --title "Dataset ${COMMIT:0:12}: its signatures differ from the docs" \
    --body-file "$4" || true
  echo "::error::the dataset's signatures differ from the docs: not published"
  exit 1
  ;;
release)
  if [ "$DRY_RUN" != "false" ]; then echo "::error::a dry run publishes nothing"; exit 1; fi
  # published meanwhile, by another run of this commit's (the plan saw no release): that one stands
  if [ "$EXISTS" != "true" ] && gh release view "$TAG" -R "$GITHUB_REPOSITORY" > /dev/null 2>&1; then
    echo "::notice::$TAG was published while this run extracted it: left as it is"
    exit 0
  fi
  repo=$(python3 -c "import json; print(json.load(open('data/settings.json'))['extractor']['repo'])")
  checked=$(head -2 "$3" | tr '\n' ' ')
  notes="The dataset (S2) of TauCetiProject/TauCeti at $COMMIT, by trust-extract $EXTRACTOR_TAG ($repo). $checked"
  if [ "$EXISTS" = "true" ]; then
    gh release upload "$TAG" "$2" -R "$GITHUB_REPOSITORY" --clobber
    gh release edit "$TAG" -R "$GITHUB_REPOSITORY" --notes "$notes"
  else
    gh release create "$TAG" "$2" -R "$GITHUB_REPOSITORY" --latest=false \
      --title "Dataset for Tau Ceti $COMMIT" --notes "$notes"
  fi
  ;;
*) sed -n '2,8s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac
