# Binary build scripts

Windows and macOS binary builds for OpenSesame 5.0 (`osgood`). The platform
folders follow the same layout:

```txt
scripts/<platform>/
  build-env.sh                         # create env/opensesame-py<tag>
  pack.sh                              # build env + write artifacts to ./dist
  requirements.in                      # platform-specific requirements input
  environment-py<tag>-<target>.txt     # fully pinned lockfiles
  dist/                                # build output (ignored by git)
```

Shared files:

```txt
scripts/excludes.txt                   # packages intentionally not bundled
scripts/versions.env                   # exact Python, uv, and macOS target versions
scripts/compile-lockfiles.sh           # regenerate all lockfiles
scripts/update-versions.sh             # selective version updates
```

Python 3.14 is the default build. Python 3.10 is also built as a compatibility
environment for libraries that have not been ported to newer Python versions.
No Linux binaries are produced: a bare tarball is not a proper Linux package
with application-menu integration. Linux installation remains handled by
`linux-installer.sh` and distribution packages.

## Artifacts

| Platform         | Python versions | Artifact                   |
| ---------------- | --------------- | -------------------------- |
| Windows x64      | 3.10, 3.14      | `.exe` + portable `.zip`   |
| macOS x64        | 3.10, 3.14      | `.dmg`                     |
| macOS arm64      | 3.10, 3.14      | `.dmg`                     |

Artifact names follow the upstream convention:

```txt
opensesame_<version>-py<tag>-<platform>-<arch>-1.<ext>
```

## Exact build-system versions

The Python payload, uv, runners, and GitHub Actions are pinned exactly:

- `scripts/versions.env` pins the uv version, the exact CPython maintenance
  releases used for the Python 3.10 and 3.14 builds, and the macOS deployment
  target used by uv (currently 15.0, matching the app bundle's minimum).
- `.github/workflows/build.yaml` pins exact runner labels (currently
  `windows-2025`, `macos-26-intel`, and `macos-26`, rather than floating
  `*-latest` labels) and pins GitHub Actions by commit SHA.
- The build scripts verify that the uv executable matches `versions.env`, so a
  local uv installation at a different version fails immediately rather than
  producing a differently resolved or differently installed environment. Set
  `UV=/path/to/uv` when multiple uv versions are installed.
- The CI matrix labels jobs by Python series (`3.10` or `3.14`) only. It does
  not select the interpreter patch version; that always comes from
  `versions.env`.

## Locked environments

Environments are built with [uv](https://docs.astral.sh/uv/), without conda.
Each target ships a fully pinned lockfile generated from that platform's
`requirements.in` and the shared exclusions in `scripts/excludes.txt`:

- `pygame` is excluded because `pygame-ce` supplies the `pygame` module.
- `ffpyplayer` is excluded; only PsychoPy's ffpyplayer video/camera backend is
  unavailable.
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

Some requirements are platform-specific: macOS and Windows have separate
`requirements.in` files and separate lockfiles. A selective dependency update
recompiles all of them; uv changes a target lockfile only where the selected
package is present and compatible with that target.

## Updating versions

Use `scripts/update-versions.sh` for both build-system versions and Python
dependencies. Arguments are `key=value` pairs and can be combined.

Build-system examples:

```bash
scripts/update-versions.sh python=3.14.10       # infer the Python 3.14 series
scripts/update-versions.sh python3.10=3.10.22   # update only Python 3.10
scripts/update-versions.sh uv=0.13.12
scripts/update-versions.sh setup-uv=v10.4.2
scripts/update-versions.sh windows-runner=windows-2025
scripts/update-versions.sh macos-x64-runner=macos-26-intel \
                           macos-arm64-runner=macos-26
```

Dependency examples:

```bash
scripts/update-versions.sh pyqt_code_editor=2.0.1
scripts/update-versions.sh python=3.14.10 pyqt_code_editor=2.0.1
```

Because the workflow requires verified uv checksums, a uv update is accepted
only when the pinned `setup-uv` action can verify that uv release. If a newer
uv needs a newer action, update both in one invocation, for example
`scripts/update-versions.sh uv=0.13.12 setup-uv=v10.4.2`.

A dependency argument selectively re-resolves that package to the requested
exact version while preserving unrelated existing pins where the resolver can.
Platform compatibility is still respected: a package can therefore remain at
different versions in different Python/platform lockfiles when no single
version is compatible everywhere.

For a wholesale refresh, compile all lockfiles against the current package
indexes:

```bash
UPGRADE=1 scripts/compile-lockfiles.sh
```

Use this wholesale refresh for the first `5.0.0a1` binary build so that the
release starts from freshly resolved lockfiles. Routine later updates should
normally use the selective form above, producing small reviewable diffs. The
lockfiles are release inputs and should be reviewed like code.

## Release workflow

The normal release flow is: update versions → commit → push → trigger → done.

1. Update dependency or build-system versions as needed:

   ```bash
   scripts/update-versions.sh pyqt_code_editor=2.0.1
   # or, for a fresh major/prerelease lockfile set:
   UPGRADE=1 scripts/compile-lockfiles.sh
   ```

2. Review the resulting diff. Lockfile changes should correspond to the
   requested update plus unavoidable resolver consequences.

3. Commit and push the updated lockfiles, `versions.env`, and workflow.

4. Trigger validation and packaging:
   - pull requests targeting `osgood` validate the complete matrix;
   - a manual `workflow_dispatch` build uploads workflow artifacts with
     seven-day retention;
   - publishing a GitHub release uploads the artifacts directly as release
     assets.

This keeps packaged-release cadence explicit: the maintainer chooses which
releases receive large binary packages, while smaller updates can continue to
use OpenSesame's automatic updater.

GitHub only exposes `workflow_dispatch` for workflow files present on the
repository's default branch, so manual builds become available once this
workflow reaches that branch. Release builds use the workflow file from the
tagged release ref and therefore also work for releases tagged from `osgood`.

## Windows

Requires Git Bash, the exact uv version from `versions.env`, NSIS 3
(`makensis`), and 7-Zip. `MAKENSIS` and `SEVENZIP` can override tool paths.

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

Requires the exact uv version from `versions.env` and the pinned build tools
in `macos/build-tools-requirements.lock.txt` (`dmgbuild`). The current binary
payload requires macOS 15 or newer, which is reflected in the bundle's
`LSMinimumSystemVersion`.

```bash
cd scripts/macos
source ../versions.env
uv venv --python "${PYTHON_314_VERSION}" /tmp/os-build-tools
uv pip install --python /tmp/os-build-tools/bin/python --no-deps \
  -r build-tools-requirements.lock.txt

ARCH=arm64 PYTHON=/tmp/os-build-tools/bin/python ./pack.sh
ARCH=x64 PYTHON_VERSION=3.10 PYTHON=/tmp/os-build-tools/bin/python ./pack.sh
```

`pack.sh` runs `build-env.sh` and then `bundle_app.py` to create
`OpenSesame.app` and a `.dmg`. The app is ad-hoc signed but not notarized;
users may need to right-click → Open on first launch.
