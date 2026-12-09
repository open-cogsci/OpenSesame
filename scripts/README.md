# Build scripts

Cross-platform binary builds for this OpenSesame fork. All three platform
folders follow the same layout:

```txt
scripts/<platform>/
  build-env.sh                  # create env/opensesame-py313 (uv, pinned lockfile)
  pack.sh                       # build env + produce artifacts in ./dist
  requirements.in               # top-level deps; edit, then recompile the lock
  environment-py313-<target>.txt  # fully pinned lockfile(s), one per arch
  dist/                         # build output (.dmg / .exe+.zip / .tar.gz)
```

Artifacts follow the upstream naming convention:

```txt
opensesame_<version>-py313-<platform>-<arch>-1.<ext>
```

| Platform    | Script            | Artifact                          |
| ----------- | ----------------- | --------------------------------- |
| Windows x64 | `windows/pack.sh` | `.exe` (NSIS) + `.zip` (portable) |
| macOS x64   | `macos/pack.sh` (`ARCH=x64`)   | `.dmg` |
| macOS arm64 | `macos/pack.sh` (`ARCH=arm64`) | `.dmg` |
| Linux x64   | `linux/pack.sh`   | `.tar.gz` + `.deb` (`pack-deb.sh`) |

## Environments

Environments are built with [uv](https://docs.astral.sh/uv/) — no conda. Each
platform ships a **fully pinned lockfile** (`environment-py313-<target>.txt`,
~200 packages with exact versions) generated from `requirements.in`:

```bash
uv pip compile requirements.in -o environment-py313-<target>.txt \
  --python-version 3.13 --python-platform <target-platform>
```

| Lockfile                              | `--python-platform`         |
| ------------------------------------- | ---------------------------- |
| `windows/environment-py313-win64.txt` | `x86_64-pc-windows-msvc`     |
| `macos/environment-py313-macos-x64.txt`   | `x86_64-apple-darwin`    |
| `macos/environment-py313-macos-arm64.txt` | `aarch64-apple-darwin`   |
| `linux/environment-py313-linux-x64.txt` | `x86_64-unknown-linux-gnu` |

The linux lock uses `--prerelease if-necessary`; note the resolver still
picks `numpy==2.6.0rc1`/`pyparsing==3.3.4rc1` (the newest matching releases
are RCs — every subset resolves stable, likely a uv resolver edge case).

`build-env.sh` creates a self-contained CPython prefix (uv's
python-build-standalone distribution, copied to `env/opensesame-py313`),
installs the lockfile with `uv pip install --system`, then installs
`opensesame-core` from the local checkout with `--no-deps` — all of its
dependencies are pinned inside the lockfile. The lockfiles are reviewed like
code: regenerate and commit them when bumping dependencies for a release.

OpenSesame itself is always installed from this repository checkout (not PyPI)
via the `OPENSESAME_SRC` environment variable, which defaults to the repo root.

## CI

`.github/workflows/build.yaml` builds all artifacts on `workflow_dispatch`,
`push`, and `pull_request`, uploading them as workflow artifacts (`release`
artifacts on the default branch, `debug` elsewhere).

## Windows

Requires Git Bash and uv. NSIS 3 (`makensis`) and 7-Zip are needed for
packaging (`MAKENSIS`/`SEVENZIP` env vars override tool paths); CI installs
them via choco.

```bash
cd scripts/windows
./pack.sh            # produces .exe + .zip in ./dist
./pack.sh --zip      # portable zip only
./pack.sh --exe      # NSIS installer only
```

Payload files (`py/`, `bat/`, `ico/`, `misc/`, `nsi/`) are vendored from
`open-cogsci/opensesame-windows-build-scripts` (GPLv3, see `windows/copying`).

## macOS

Requires uv and the build tools in `macos/build-tools-requirements.lock.txt` (pinned; input is `build-tools-requirements.txt`)
(`dmgbuild`, `six`).

```bash
cd scripts/macos
python3 -m venv /tmp/os-build-tools
/tmp/os-build-tools/bin/pip install -r build-tools-requirements.lock.txt
PYTHON=/tmp/os-build-tools/bin/python ./pack.sh          # x64 dmg
ARCH=arm64 PYTHON=/tmp/os-build-tools/bin/python ./pack.sh  # arm64 dmg
```

`pack.sh` runs `build-env.sh` then `bundle_app.py` (adapted from
`conda_env_to_app.py` in `opensesame-macosx-build-scripts`, GPLv3) to build
`OpenSesame.app`, then `dmgbuild` via `settings.py`. The app is
unsigned/ad-hoc signed; users on Apple Silicon may need to right-click →
Open on first launch.

## Linux

Requires uv, ffmpeg libraries (`libavcodec60 libavformat60 libavutil58
libswscale7` on Ubuntu 24.04, for ffpyplayer), and the system libraries:
`libgtk-3-0 libgl1 libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0`.

```bash
cd scripts/linux
./pack.sh       # .tar.gz in ./dist
./pack-deb.sh   # .deb (reuses ./env if present)
```

The tarball contains the relocatable CPython prefix; `pack.sh` rewrites
console-script shebangs to a relative trampoline so it works unpacked
anywhere. Users unpack the tarball anywhere and run `<dir>/bin/opensesame`.

`pack-deb.sh` installs the same env to `/opt/opensesame/env` with
`/usr/bin/opensesame`, the `mime/` desktop entry, icon and MIME type
registered via `postinst`. Requires `dpkg-deb` (amd64 only — arm64 was
dropped: wxPython/psychtoolbox have no aarch64 wheels and would need
source builds).

The tarball contains the relocatable CPython prefix; `pack.sh` rewrites
console-script shebangs to a relative trampoline so it works unpacked
anywhere. Users unpack the tarball anywhere and run `<dir>/bin/opensesame`.
