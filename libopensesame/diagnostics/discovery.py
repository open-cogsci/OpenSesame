"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.

Discovery for the system diagnostics: which backends exist, and which items
opt in to the diagnostics through `auto_diagnostics`.

Importing this module does not import a backend (pygame, PsychoPy,
expyriment), and neither does reading the backend list. Building the items
on the throw-away `Experiment` is a different matter: an item's module may
import whatever it needs, and `quest_staircase_init` imports psychopy at
module level. For that reason, discovery is run in a child process, where a
crash on import cannot take the orchestrator down.

The `auto_diagnostics` attribute
--------------------------------
A class attribute on an item class, with these semantics:

======== ==================================================================
Value    Meaning
======== ==================================================================
`False`  The item is not included in the diagnostics. This is the default,
         set on `Item` itself, so that every item is skipped unless it opts
         in. An `Item` subclass that does not define the attribute inherits
         this default.
`None`   Same as `False`.
`True`   Included, run with the default variables.
`{}`     Included, run with the default variables. (Note: `{}` is falsy but
         means "included", so never test the attribute for truthiness.)
dict     Included. After the item is created, each key/value is set on
         `item.var`, overriding the defaults.
======== ==================================================================

The attribute is inherited. Put it on concrete item classes, and never on a
base class other than `Item` (see `is_inherited()`): a subclass rarely wants
a base class's overrides. `Synth(Sampler)` must set its own value, or it
inherits the sampler's `sample` variable. A subclass can opt out of an
inherited opt-in by setting `False`.

An optional second attribute, `auto_diagnostics_note` (str), is copied into
the report. Use it to qualify a pass, for example: "Dummy mode: no joystick
hardware was exercised."

Values must be plain values or pool-relative file names. Anything that
refers to a file must name a file that the harness puts in the pool.

Old-style plugins (API <= 3.3) do not derive from `Item` and have no
`auto_diagnostics`; they are never included.
"""

from __future__ import annotations

import dataclasses

from libopensesame import metadata
from openexp.backend import backend_info

# The item types that are containers or otherwise need a fixture, and are
# therefore not candidates for the item diagnostics in v1. See the plan,
# section 4.5. These are listed as SKIPPED ("needs a fixture") in the report,
# so that the gap is visible.
FIXTURE_ITEMS = frozenset({'coroutines', 'quest_staircase_next'})

# The item types that are never run as items in their own right, because
# running them in the harness would not be meaningful or would block.
EXCLUDED_ITEMS = frozenset({'sequence', 'loop', 'form_base'})
EXCLUDED_BACKEND_NAMES = frozenset({'osweb'})


@dataclasses.dataclass(frozen=True)
class ItemSpec:
    """An item type that is a candidate for the diagnostics.

    Attributes
    ----------
    item_type : str
        The item type, for example `keyboard_response`.
    variables : dict
        The variables to set on the item after it is created. Empty for
        `True`.
    note : str or None
        The item's `auto_diagnostics_note`, if it has one.
    """

    item_type: str
    variables: dict
    note: str | None = None
    # Whether the attribute was defined on the item's own class (False) or
    # inherited from a base class (True). An inherited attribute is usually a
    # mistake: the plan's rule is to put it on concrete classes only, because
    # a subclass rarely wants the base class's overrides. The diagnostics run
    # the item anyway, but a basic test lists every inherited attribute, so
    # that it shows up in review.
    inherited: bool = False


@dataclasses.dataclass(frozen=True)
class BackendSpec:
    """A backend that the diagnostics know about.

    Attributes
    ----------
    name : str
        The backend name, for example `legacy`.
    modules : dict
        The backend module per type (`canvas`, `keyboard`, ...), as listed
        in `backend_info.yaml`.
    """

    name: str
    modules: dict


def backends() -> list[BackendSpec]:
    """The backends listed in `openexp/resources/backend_info.yaml`, in file
    order. Their names are not hard-coded, so a new backend is picked up
    automatically.

    Returns
    -------
    list of BackendSpec
    """
    return [
        BackendSpec(name=name, modules=dict(info))
        for name, info in backend_info().items()
    ]


def backend_names(exclude_list: list[str] = EXCLUDED_BACKEND_NAMES) -> list[str]:
    """The names of the known backends.

    Returns
    -------
    list of str
    """
    return [b.name for b in backends() if b.name not in exclude_list]


def _is_missing_dependency(exc: ModuleNotFoundError) -> bool:
    """Whether a `ModuleNotFoundError` from `items.new()` means that an
    optional package is missing, rather than that the item type itself is
    unknown.

    For an unknown core type, `ItemStore.new()` tries to import
    `libopensesame.<type>`, and the missing module is that whole dotted name.
    For a plugin with a missing dependency, the missing module is the
    dependency (for example `serial` or `psychopy`).

    Parameters
    ----------
    exc : ModuleNotFoundError

    Returns
    -------
    bool
    """
    name = exc.name or ''
    return not name.startswith('libopensesame.') and name not in ('', None)


def missing_dependency(exc: ModuleNotFoundError) -> str | None:
    """The name of the missing optional package, if the exception is one.

    Parameters
    ----------
    exc : ModuleNotFoundError

    Returns
    -------
    str or None
    """
    return exc.name if _is_missing_dependency(exc) else None


def read_auto_diagnostics(obj) -> object:
    """The effective `auto_diagnostics` value of an item class or instance.

    The attribute is looked up on the class of `obj` when `obj` is an
    instance, so that old-style plugins (whose class is not easily reachable)
    work too. Never test the result for truthiness: `{}` means "included".

    Parameters
    ----------
    obj : type or object
        An item class or an item instance.

    Returns
    -------
    object
        The raw attribute value, or `None` when it is absent.
    """
    cls = obj if isinstance(obj, type) else type(obj)
    return getattr(cls, 'auto_diagnostics', None)


def is_inherited(obj) -> bool:
    """Whether an item's `auto_diagnostics` comes from a base class.

    With the default (`False`) on `Item`, every subclass that does not
    define the attribute inherits *something*; that is the intended default
    and not a mistake. The flag is therefore only meaningful for items that
    opt in: an inherited opt-in applies a base class's overrides to a
    subclass, which is usually unintended (plan, risk 1).

    Parameters
    ----------
    obj : type or object
        An item class or an item instance.

    Returns
    -------
    bool
        True if the class itself does not define the attribute but a base
        class does.
    """
    cls = obj if isinstance(obj, type) else type(obj)
    if 'auto_diagnostics' in vars(cls):
        return False
    return getattr(cls, 'auto_diagnostics', None) is not None


def is_included(value) -> bool:
    """Whether an `auto_diagnostics` value means "included".

    Parameters
    ----------
    value : object
        The raw attribute value.

    Returns
    -------
    bool
    """
    return value is not None and value is not False


def variables_for(value) -> dict:
    """The variables to set on an item for an `auto_diagnostics` value.

    Parameters
    ----------
    value : object
        The raw attribute value.

    Returns
    -------
    dict
        Empty for `True`; the dict itself for a dict. A `None` is returned as
        an empty dict, so that the caller does not have to special-case it.
    """
    if isinstance(value, dict):
        return dict(value)
    return {}


def discover_items(
    experiment, item_types: list[str] | None = None, include_excluded: bool = False
) -> tuple[list[ItemSpec], list[dict]]:
    """Finds the item types that opt in to the diagnostics.

    Every candidate is instantiated once on the throw-away `experiment`,
    through `experiment.items.new()`, because that is the same path that
    the harness uses and the only one that works for old-style plugins. An
    item type that fails to build is reported in the second return value,
    and is not a failure of the diagnostics.

    Parameters
    ----------
    experiment : experiment
        A throw-away experiment. Not the user's experiment.
    item_types : list of str, optional
        The item types to consider. `None` for all known types: the built-in
        types plus every plugin.
    include_excluded : bool, optional
        Also consider the item types in `EXCLUDED_ITEMS`.

    Returns
    -------
    tuple
        A (specs, problems) tuple. `specs` is a list of `ItemSpec`, in
        alphabetical order of the item type. `problems` is a list of dicts
        with `item_type`, `type` (`missing_dependency` or `exception`) and
        `message`, for item types that could not be built.
    """
    if item_types is None:
        item_types = list(experiment.items.built_in_types)
        for plugin in experiment.plugin_manager:
            if plugin.name not in item_types:
                item_types.append(plugin.name)
    specs, problems = [], []
    for item_type in sorted(set(item_types)):
        if not include_excluded and item_type in EXCLUDED_ITEMS:
            continue
        try:
            item = experiment.items.new(
                item_type, name=f'discover_{item_type}', allow_rename=False
            )
        except ModuleNotFoundError as exc:
            dependency = missing_dependency(exc)
            problems.append(
                {
                    'item_type': item_type,
                    'type': 'missing_dependency' if dependency else 'exception',
                    'missing_dependency': dependency,
                    'message': str(exc),
                }
            )
            continue
        except Exception as exc:  # noqa: BLE001  (reported, not raised)
            problems.append(
                {
                    'item_type': item_type,
                    'type': 'exception',
                    'missing_dependency': None,
                    'message': f'{type(exc).__name__}: {exc}',
                }
            )
            continue
        try:
            value = read_auto_diagnostics(item)
            if is_included(value):
                specs.append(
                    ItemSpec(
                        item_type=item_type,
                        variables=variables_for(value),
                        note=getattr(type(item), 'auto_diagnostics_note', None),
                        inherited=is_inherited(item),
                    )
                )
        finally:
            del experiment.items[f'discover_{item_type}']
    return specs, problems


def discover(item_types: list[str] | None = None) -> dict:
    """Discovers the backends and the opted-in items on a fresh experiment.

    This is a convenience wrapper for `discover_items()` that creates the
    throw-away `Experiment` itself. It does not import a backend.

    Parameters
    ----------
    item_types : list of str, optional
        See `discover_items()`.

    Returns
    -------
    dict
        A JSON-able dict with `opensesame_version`, `backends` (names),
        `items` (a list of `{item_type, variables, note}`), `problems`
        (a list of `{item_type, type, missing_dependency, message}`), and
        `excluded` (the item types that need a fixture or are containers).
    """
    # Imported here, not at the top, so that importing this module stays
    # free of the experiment machinery (and of its logger).
    from libopensesame.experiment import experiment

    specs, problems = discover_items(experiment(string=None), item_types)
    return {
        'opensesame_version': metadata.__version__,
        'backends': backend_names(),
        'items': [
            {
                'item_type': s.item_type,
                'variables': s.variables,
                'note': s.note,
                'inherited': s.inherited,
            }
            for s in specs
        ],
        'problems': problems,
        'excluded': sorted(FIXTURE_ITEMS | EXCLUDED_ITEMS),
    }
