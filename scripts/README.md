# Binary build scripts

Cross-platform binary builds for OpenSesame 5.0 (`osgood`). The three platform
folders follow the same layout:

```txt
scripts/<platform>/
  build-env.sh                         # create env/opensesame-py<tag>
  pack.sh                              # build env + write artifacts to ./dist
  requirements.in                      # top-level requirements input
  environment-py<tag>-<target>.txt     # fully pinned lockfiles
  dist/                                # build output (ignored by git)
```

Shared files:

```txt
scripts/excludes.txt                   # packages intentionally not bundled
scripts/compile-lockfiles.sh           # regenerate all lockfiles
```

Python 3.14 is the default build. Python 3.10 is also built as a compatibility
environment for libraries that have not been ported to newer Python versions.

## Artifacts

| Platform         | Python versions | Artifact          |
| ---------------- | --------------- | ----------------- |
| Windows x64      | 3.10, 3.14      | `.exe` + portable `.zip` |
| macOS x64        | 3.10, 3.14      | `.dmg`            |
| macOS arm64      | 3.10, 3.14      | `.dmg`            |
| Linux x64        | 3.10, 3.14      | `.tar.gz`         |

Artifact names follow the upstream convention:

```txt
opensesame_<version>-py<tag>-<platform>-<arch>-1.<ext>
```

Linux does not produce a `.deb`; Linux installation remains handled by
`linux-installer.sh` or by unpacking the tarball.

## Locked environments

Environments are built with [uv](https://docs.astral.sh/uv/), without conda.
Each target ships a fully pinned lockfile generated from that platform's
`requirements.in` and the shared exclusions in `scripts/excludes.txt`:

- `pygame` is excluded because `pygame-ce` supplies the `pygame` module.
- `ffpyplayer` is excluded, matching `linux-installer.sh`; only PsychoPy's
  ffpyplayer video/camera backend is unavailable.
- `gevent` and `tables` are excluded, matching the `osgood` test environment.
  OpenSesame does not use PsychoPy/ioHub, and these dependencies are difficult
  to provide consistently across all Python/platform combinations.
- `pywinhook` is excluded on Windows for the same reason: it only serves
  PsychoPy/ioHub input hooks and has no Python 3.14 wheel.

The top-level requirements mirror `linux-installer.sh`. Because
`opensesame-core` is installed from the checked-out source with `--no-deps`,
its dependencies from `pyproject.toml` are listed explicitly in
`requirements.in` and therefore frozen in the lockfiles. `opensesame-core`
itself is omitted from the lockfiles so extension dependencies cannot pull a
stable release from PyPI into the environment. Installation uses `--no-deps`:
the lockfile is already a flattened environment, and dependency re-resolution
would otherwise reintroduce intentionally excluded packages.

Regenerate all lockfiles after dependency changes:

```bash
scripts/compile-lockfiles.sh       # preserve existing pins where possible
UPGRADE=1 scripts/compile-lockfiles.sh  # re-resolve everything
```

The lockfiles are release inputs and should be reviewed like code. Updating a
dependency for a release should produce a small, reviewable lockfile diff.

## CI and release cadence

`.github/workflows/build.yaml` validates the complete Windows/macOS/Linux and
Python 3.10/3.14 matrix on pull requests targeting `osgood`. Pull-request
builds do not upload the large artifacts.

Manual `workflow_dispatch` builds upload workflow artifacts with seven-day
retention. Builds triggered by publishing a GitHub release upload the artifacts
directly as release assets. This keeps packaged-release cadence explicit: the
maintainer chooses which releases receive large binary packages, while smaller
updates can continue to use OpenSesame's automatic updater.

GitHub only exposes `workflow_dispatch` for workflow files present on the
repository's default branch, so manual builds become available once this
workflow reaches that branch. Release builds use the workflow file from the
tagged release ref and therefore also work for releases tagged from `osgood`.

## Windows

Requires Git Bash, uv, NSIS 3 (`makensis`), and 7-Zip. `MAKENSIS` and
`SEVENZIP` can override tool paths.

```bash
cd scripts/windows
./pack.sh                          # Python 3.14, .exe + .zip
PYTHON_VERSION=3.10 ./pack.sh      # Python 3.10
./pack.sh --zip                    # portable zip only
./pack.sh --exe                    # NSIS installer only
```

Payload files (`py/`, `bat/`, `ico/`, `nsi/`) are vendored from
`open-cogsci/opensesame-windows-build-scripts` (GPLv3, see `windows/copying`).

## macOS

Requires uv and the pinned build tools in
`macos/build-tools-requirements.lock.txt` (`dmgbuild`). The current
binary payload requires macOS 15 or newer, which is reflected in the bundle's
`LSMinimumSystemVersion`.

```bash
cd scripts/macos
python3 -m venv /tmp/os-build-tools
/tmp/os-build-tools/bin/pip install -r build-tools-requirements.lock.txt

ARCH=arm64 PYTHON=/tmp/os-build-tools/bin/python ./pack.sh
ARCH=x64 PYTHON_VERSION=3.10 PYTHON=/tmp/os-build-tools/bin/python ./pack.sh
```

`pack.sh` runs `build-env.sh` and then `bundle_app.py` to create
`OpenSesame.app` and a `.dmg`. The app is ad-hoc signed but not
notarized; users may need to right-click → Open on first launch.

## Linux

Requires uv. The tarball contains the relocatable CPython prefix; `pack.sh`
rewrites console-script shebangs to a relative trampoline so it works when
unpacked anywhere.

```bash
cd scripts/linux
./pack.sh                          # Python 3.14
PYTHON_VERSION=3.10 ./pack.sh      # Python 3.10
```

Users unpack the tarball and run `<dir>/bin/opensesame`. The target system
needs the normal Qt/WebEngine runtime libraries. On Ubuntu 24.04 these include
`libgl1`, `libegl1`, `libxkbcommon0`, `libdbus-1-3`, `libfontconfig1`,
`libxcb-cursor0`, `libnss3`, `libnspr4`, `libasound2t64`, `libgbm1`,
`libxcomposite1`, `libxdamage1`, `libxrandr2`, and `libxtst6`. PortAudio
(`libportaudio2`) is required for sounddevice audio.
