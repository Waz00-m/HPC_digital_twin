#!/bin/bash
#SBATCH --job-name=smartbin-models
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=4G
#SBATCH --time=00:30:00
#SBATCH --output=smartbin-%j.out
set -euo pipefail
# Submit from the repository root; add the site's account/partition as needed.
export SMARTBIN_ROOT="${SMARTBIN_ROOT:-$SLURM_SUBMIT_DIR}"
export SMARTBIN_WORKERS="${SMARTBIN_WORKERS:-$SLURM_CPUS_PER_TASK}"
exec bash "$SMARTBIN_ROOT/deploy/hpc/run-models.sh"
