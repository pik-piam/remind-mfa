#!/bin/sh
# Smoke test: run one model in the container with a bound /output directory
# and assert that export files were written.
#
# Usage: test_run.sh <sif> <output_dir> [model]
set -eu

sif="$1"
outdir="$2"
model="${3:-steel}"

rm -rf "$outdir"
mkdir -p "$outdir"

apptainer run --bind "$outdir:/output" "$sif" run --model "$model"

# each model run exports into its own run folder, named <prefix>_<model>_<scenario>_<regions>
exports="$(find "$outdir" -path "*_${model}_*" -type f | head -1)"
if [ -z "$exports" ]; then
    echo "FAIL: no export files for $model in $outdir" >&2
    exit 1
fi
echo "OK: export files for $model present in $outdir"
