# Unit tests

The unit tests are organized into three groups of sub-tests, which correspond
to the three sub-folders of the `tests` folder:

- `basic/` — Basic functionality that does not require a running experiment
  or a graphical user interface. This includes the syntax tests, the
  read/write tests, the color tests, etc. These tests are fast and can be
  run anywhere.
- `headless/` — Full experiments are executed headless (i.e. on a virtual,
  offscreen display) to check that the full runtime works. All rendering is
  emulated (`SDL_VIDEODRIVER=dummy` for the legacy backend, offscreen Qt),
  so no real display is needed and no windows are opened on the user's
  desktop.
- `gui/` — The PyQt graphical user interface. These tests start the actual
  application on an offscreen (virtual) display
  (`QT_QPA_PLATFORM=offscreen`), so no X server or Wayland session is
  needed, and no windows are opened on the user's desktop.

Shared configuration for all three groups lives in the `config/` folder, and
example experiments and other test data live in the `data/` folder.

To run the full suite in isolated Python 3.10 and 3.14 environments:

~~~bash
./run-tests.sh
~~~

To test just one of these versions, or to pass additional arguments to pytest:

~~~bash
./run-tests.sh 3.10
./run-tests.sh 3.14 tests/basic -x
~~~

The script uses `uv run --isolated --locked --no-sources`. OpenSesame itself is
installed editable from this checkout; every other dependency comes from PyPI
according to `uv.lock`. Your persistent development `.venv` and any local
editable dependency checkouts are not used. If `pyproject.toml` changes, run
`uv lock` and commit the updated lockfile before running the tests.

## Pre-push hook

To run the full suite before every push, enable the versioned Git hooks once
per clone:

~~~bash
git config core.hooksPath .githooks
~~~

The pre-push hook runs `./run-tests.sh` and prevents the push if the tests fail.
A push can be skipped for one time with `git push --no-verify`, for example
when making a work-in-progress backup.

To run a single group in the current environment instead:

~~~bash
pytest tests/basic
pytest tests/headless
pytest tests/gui
~~~
