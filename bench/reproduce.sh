#!/usr/bin/env bash
# Reproduce every number on the /bench page: all models x all test sets, then site.json.
#   bench/reproduce.sh                       # default models and sets
#   bench/reproduce.sh seraph-flash test_unseen,test_mayday
# Models whose key is missing or whose endpoint does not answer are skipped (the run says why).
# test_noisy must exist first: uv run --project bench --with modal python bench/make_noisy.py
#   bench/reproduce.sh v1                    # the bench v1 matrix (2 Dec 2026), see below
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${1:-}" = "v1" ]; then
  # Seraph Flash and its base on the Flash tasks, Seraph 120B and its base (the Modal teacher) on MAYDAY_LUNAR +
  # RECONCILE, every set; Token Factory and gpt-5.4-mini on all of test_real and a 300-example sample of test_unseen
  # (60 per task, whole incidents, seed 0). test_real is rebuilt with agent-2's label check first.
  R="uv run --project bench python bench/run.py --concurrency 8"
  uv run --project bench --group dev pytest bench -q
  uv run --no-project --python 3.12 python bench/sets/real/label_check_agent2.py
  uv run --project bench python bench/incident_profile.py
  for m in seraph-flash lightning-base; do
    $R --models $m --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK --sets test_unseen,test_real,test_noisy &
  done
  for m in seraph-120b teacher; do
    $R --models $m --tasks MAYDAY_LUNAR,RECONCILE --sets test_unseen,test_mayday,test_real,test_noisy &
  done
  ( $R --models nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b --sets test_unseen --n 60 &&
    $R --models nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b --sets test_real ) &
  ( $R --models gpt-5.4-mini --sets test_unseen --n 60 && $R --models gpt-5.4-mini --sets test_real ) &
  wait
  uv run --project bench python bench/report.py
  uv run --project bench python bench/same_examples.py
  exit 0
fi
MODELS="${1:-seraph-flash,seraph-120b,lightning-base,teacher,nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b,gpt-5.4-mini}"
SETS="${2:-test_unseen,test_mayday,test_real,test_noisy}"
uv run --project bench --group dev pytest bench -q
uv run --project bench python bench/incident_profile.py
uv run --project bench python bench/run.py --models "$MODELS" --sets "$SETS" --concurrency 8
uv run --project bench python bench/report.py
