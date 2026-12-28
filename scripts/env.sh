# Source from the project root.
export PYTHONPATH="$PWD/src"
export XDG_CACHE_HOME="$PWD/.cache"
export MPLCONFIGDIR="$PWD/.cache/matplotlib"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
# The locked macOS sklearn wheel ships the LLVM runtime required by XGBoost.
export DYLD_FALLBACK_LIBRARY_PATH="$PWD/.venv/lib/python3.11/site-packages/sklearn/.dylibs${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
export PATH="$PWD/.venv/bin:$PATH"

export PYTHONUNBUFFERED=1
