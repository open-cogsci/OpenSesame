# Build scripts

Cross-platform binary builds for this OpenSesame fork. All artifacts follow the
upstream naming convention:

```txt
opensesame_<version>-py313-<platform>-<arch>-1.<ext>
```

| Platform    | Script                                     | Artifact                          |
| ----------- | ------------------------------------------ | --------------------------------- |
| Windows x64 | `windows/build-env.sh` + `windows/pack.sh` | `.exe` (NSIS) + `.zip` (portable) |
| macOS x64   | `macos/build.sh` (`ARCH=x64`)              | `.dmg`                            |
| macOS arm64 | `macos/build.sh` (`ARCH=arm64`)            | `.dmg`                            |
| Linux x64   | `linux/build-env.sh` + `linux/pack.sh`     | `.tar.gz` (conda-pack)            |

OpenSesame itself is always installed from this repository checkout (not PyPI)
via the `OPENSESAME_SRC` environment variable, which defaults to the repo root.

## CI

`.github/workflows/build.yaml` builds all artifacts on `workflow_dispatch` and
on `v*` tags (tags also create a GitHub release with all files attached).

## Windows

Requires Git Bash, conda on PATH, NSIS 3 (`makensis`), and 7-Zip
(`MAKENSIS`/`SEVENZIP` env vars override tool paths).

```bash
cd scripts/windows
./build-env.sh   # creates conda env at ./conda/opensesame-py313
./pack.sh        # produces .exe + .zip
./pack.sh --zip  # portable zip only
```

Payload files (`py/`, `bat/`, `ico/`, `misc/`, `nsi/`, `pip_reqs/`) and the
NSI template are vendored from `open-cogsci/opensesame-windows-build-scripts`
(GPLv3, see `windows/copying`). `opensesame-core` was removed from
`pip_reqs/py313.txt`; it is installed from the local checkout instead.

## macOS

Requires Miniconda (`CONDA_HOME` overrides `~/miniconda3`) and the build tools
in `macos/build-tools-requirements.txt` (`dmgbuild`, `six`, `python-magic`;
`python-magic` needs `brew install libmagic`).

```bash
cd scripts/macos
python3 -m venv /tmp/os-build-tools
/tmp/os-build-tools/bin/pip install -r build-tools-requirements.txt
PYTHON=/tmp/os-build-tools/bin/python ./build.sh          # x64 dmg
ARCH=arm64 PYTHON=/tmp/os-build-tools/bin/python ./build.sh  # arm64 dmg
```

`conda_env_to_app.py`, `osxrelocator.py`, `settings.py`, `build-env.sh`,
`requirements.txt`, and `opensesame_resources/` are adapted from
`opensesame-macosx-build-scripts` (GPLv3). The app is unsigned/ad-hoc signed;
users on Apple Silicon may need to right-click → Open on first launch.

## Linux

Requires Miniconda, `conda-pack`
(`conda install -n base -c conda-forge conda-pack`), and system libraries:
`libgtk-3-0 libgl1 libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0`.

```bash
cd scripts/linux
./build-env.sh   # creates conda env opensesame-py313
./pack.sh        # produces opensesame_<ver>-py313-linux-x64-1.tar.gz
```

The pip steps mirror `linux-installer.sh` (the repo's venv-based installer),
except `opensesame-core` comes from the local checkout. Users unpack the
tarball anywhere and run `<dir>/bin/opensesame`.
