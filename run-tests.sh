#!/usr/bin/env bash
# Run the test suite in clean, isolated Python environments. By default, the 
# GUI test are excluded, because they are very time consuming and tend to time
# out in the CI.
#
# With no arguments, test both supported Python versions. With one argument,
# test only that version; this is used by the GitHub Actions matrix. Additional
# arguments are passed to pytest.
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ $# -ge 1 && $1 != -* ]]; then
    python_versions=("$1")
    shift
else
    python_versions=(3.10 3.14)
fi

pytest_args=("$@")
if [[ ${#pytest_args[@]} -eq 0 ]]; then
    pytest_args=(tests/ -q --ignore=tests/gui/)
fi

if [[ ! -f uv.lock ]]; then
    echo 'error: uv.lock is missing; run `uv lock` and commit it first' >&2
    exit 2
fi

export QT_QPA_PLATFORM=offscreen
export QTWEBENGINE_DISABLE_SANDBOX=1
export QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu
export SDL_VIDEODRIVER=dummy
export SDL_AUDIODRIVER=dummy

status=0
for python_version in "${python_versions[@]}"; do
    echo "=== Testing with Python ${python_version} ==="
    # --isolated keeps the persistent development .venv out of the test run.
    # OpenSesame itself remains editable; --no-sources ensures that every
    # other dependency comes from its published PyPI metadata, not a local
    # [tool.uv.sources] override. --locked makes an outdated lockfile an error.
    uv run \
        --isolated \
        --locked \
        --no-sources \
        --no-default-groups \
        --group test \
        --python "$python_version" \
        python -m pytest "${pytest_args[@]}" || status=$?
done

exit "$status"
