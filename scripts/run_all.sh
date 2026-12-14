#!/usr/bin/env bash
# Tüm değerlendirme ve deneyleri tek komutla yeniden üretir.  SKIP_GPU=1 ./scripts/run_all.sh → yalnızca analiz
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
cd "$(dirname "$0")/.."
mkdir -p results/logs
[ "${SKIP_GPU:-0}" = "1" ] || python scripts/extract_bilge.py 2>&1 | tee results/logs/1_extract_bilge.log
python scripts/evaluate.py --method all 2>&1 | tee results/logs/2_evaluate.log
python scripts/experiments/run_experiments.py 2>&1 | tee results/logs/3_experiments.log
python scripts/experiments/linkedin.py 2>&1 | tee results/logs/4_linkedin.log
python -m pytest -q 2>&1 | tee results/logs/5_tests.log
echo "Bitti: docs/teknik_analiz.md · docs/linkedin/carousel.pdf"
