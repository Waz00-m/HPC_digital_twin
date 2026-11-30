#!/bin/bash
#PBS -N smartbin-models
#PBS -l select=1:ncpus=4:mpiprocs=4:mem=4gb
#PBS -l walltime=00:30:00
#PBS -j oe
set -euo pipefail
# Edit the resource/queue directives for the site's PBS configuration.
export SMARTBIN_ROOT="${SMARTBIN_ROOT:-$PBS_O_WORKDIR}"
export SMARTBIN_WORKERS="${SMARTBIN_WORKERS:-4}"
exec bash "$SMARTBIN_ROOT/deploy/hpc/run-models.sh"
