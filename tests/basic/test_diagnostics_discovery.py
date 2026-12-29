#!/usr/bin/env python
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
"""

import dataclasses
import sys
import unittest
from typing import ClassVar

from libopensesame.diagnostics import discovery
from libopensesame.diagnostics.discovery import (
    ItemSpec,
    backend_names,
    backends,
    discover,
    discover_items,
    is_included,
    is_inherited,
    missing_dependency,
    read_auto_diagnostics,
    variables_for,
)

# The core items that opt in, with the variables that the plan (section 3.1)
# specifies. Pinned here so that a change to an item's diagnostics shows up
# in review.
EXPECTED_CORE = {
    'keyboard_response': {'timeout': 100},
    'mouse_response': {'timeout': 100},
    'sketchpad': {'timeout': 100},
    'feedback': {'timeout': 100},
    'sampler': {'sample': 'diagnostics.wav'},
    'synth': {},
    'inline_script': {
        '_prepare': 'diagnostics_value = 1',
        '_run': 'assert diagnostics_value == 1',
    },
    'logger': {},
}


class CheckSemantics(unittest.TestCase):
    """
    desc:
        Checks the auto_diagnostics semantics from the plan, section 3.
    """

    def test_absent_means_not_included(self):
        """Without the attribute an item is not included."""

        class NoAttr:
            pass

        self.assertIsNone(read_auto_diagnostics(NoAttr))
        self.assertIsNone(read_auto_diagnostics(NoAttr()))
        self.assertFalse(is_included(None))

    def test_none_and_false_mean_not_included(self):
        """None and False both mean not included, so a subclass can opt
        out."""

        class OptOut:
            auto_diagnostics: ClassVar = False

        class ExplicitNone:
            auto_diagnostics: ClassVar = None

        for cls in (OptOut, ExplicitNone):
            self.assertFalse(is_included(read_auto_diagnostics(cls)))
            self.assertFalse(is_included(read_auto_diagnostics(cls())))
            # The attribute is defined on the class itself, not inherited
            self.assertFalse(is_inherited(cls))

    def test_true_and_empty_dict_mean_included(self):
        """True and {} both mean included with the default variables. This is
        the case where a truthiness test would go wrong."""

        class Yes:
            auto_diagnostics: ClassVar = True

        class EmptyDict:
            auto_diagnostics: ClassVar = {}

        for cls in (Yes, EmptyDict):
            value = read_auto_diagnostics(cls)
            # A truthiness test would reject {}, which does mean included
            self.assertEqual(bool(value), isinstance(value, bool))
            self.assertTrue(is_included(value))
            self.assertEqual(variables_for(value), {})

    def test_dict_means_included_with_variables(self):
        """A dict means included, and the dict is the variable override."""

        class Vars:
            auto_diagnostics: ClassVar = {'timeout': 100}

        value = read_auto_diagnostics(Vars)
        self.assertTrue(is_included(value))
        self.assertEqual(variables_for(value), {'timeout': 100})
        # A copy, so that the caller cannot mutate the class attribute
        variables_for(value)['timeout'] = 1
        self.assertEqual(Vars.auto_diagnostics, {'timeout': 100})

    def test_attribute_is_read_from_the_class(self):
        """The attribute is read from the class of an instance, so an
        instance that shadows it does not confuse discovery."""

        class Base:
            auto_diagnostics: ClassVar = True

        class Sub(Base):
            auto_diagnostics: ClassVar = {'timeout': 1}

        self.assertEqual(read_auto_diagnostics(Base()), True)
        self.assertEqual(read_auto_diagnostics(Sub()), {'timeout': 1})

    def test_inherited(self):
        """is_inherited() tells a class's own attribute from one that comes
        from a base class."""

        class Base:
            auto_diagnostics: ClassVar = True

        class Inherits(Base):
            pass

        class Own(Base):
            auto_diagnostics: ClassVar = False

        class NoneOfMine(Base):
            pass

        NoneOfMine.auto_diagnostics = None

        self.assertFalse(is_inherited(Base))
        self.assertTrue(is_inherited(Inherits))
        self.assertTrue(is_inherited(Inherits()))
        self.assertFalse(is_inherited(Own))
        self.assertFalse(is_inherited(NoneOfMine))
        self.assertFalse(is_inherited(object))

    def test_missing_dependency(self):
        """A missing optional package is told apart from an unknown item
        type by the name of the missing module."""
        self.assertEqual(
            missing_dependency(
                ModuleNotFoundError("No module named 'serial'", name='serial')
            ),
            'serial',
        )
        self.assertIsNone(
            missing_dependency(
                ModuleNotFoundError(
                    "No module named 'libopensesame.does_not_exist'",
                    name='libopensesame.does_not_exist',
                )
            )
        )
        self.assertIsNone(missing_dependency(ModuleNotFoundError('x')))

    def test_backends_come_from_backend_info(self):
        """The backends are not hard-coded and come from backend_info.yaml
        in file order."""
        names = backend_names()
        self.assertEqual(names, [b.name for b in backends()])
        for known in ('legacy', 'psycho', 'xpyriment'):
            self.assertIn(known, names)
        # Each backend has a canvas module
        for spec in backends():
            self.assertIn('canvas', spec.modules)


class CheckDiscovery(unittest.TestCase):
    """
    desc:
        Checks discovery on a real throw-away experiment.
    """

    @classmethod
    def setUpClass(cls):
        cls.found = discover()

    def test_core_items_are_opted_in(self):
        """The core items opt in with the variables from the plan."""
        found = {i['item_type']: i['variables'] for i in self.found['items']}
        for item_type, variables in EXPECTED_CORE.items():
            self.assertIn(item_type, found, msg=item_type)
            self.assertEqual(found[item_type], variables, msg=item_type)

    def test_core_items_define_their_own_attribute(self):
        """Every opted-in core item defines auto_diagnostics on its own
        class. An inherited attribute would silently apply a base class's
        overrides to a subclass (plan, risk 1).

        The only opted-in item that inherits is inline_javascript (osweb),
        a bare InlineScript subclass with no runtime of its own, for which
        the inherited Python overrides are correct (verified to pass). It is
        listed explicitly so that a new inherited opt-in shows up in review.
        """
        inherited = sorted(
            i['item_type'] for i in self.found['items'] if i['inherited']
        )
        self.assertEqual(
            inherited, ['inline_javascript'], msg='inherited auto_diagnostics'
        )

    def test_plugin_items_are_opted_in(self):
        """The plugin items from the plan are discovered through the plugin
        manager, with their notes."""
        found = {i['item_type']: i for i in self.found['items']}
        for item_type in (
            'advanced_delay',
            'notepad',
            'repeat_cycle',
            'reset_feedback',
            'quest_staircase_init',
            'form_consent',
            'form_multiple_choice',
            'form_text_display',
            'form_text_input',
            'joystick',
            'srbox',
            'touch_response',
        ):
            self.assertIn(item_type, found, msg=item_type)
        self.assertEqual(
            found['joystick']['variables'], {'_dummy': 'yes', 'timeout': 100}
        )
        self.assertIn('joystick', found['joystick']['note'])
        self.assertEqual(
            found['form_consent']['variables'],
            {
                'timeout': 100,
                'checkbox_text': 'ok',
                'checkbox_status': 'ok',
                'accept_status': 'yes',
            },
        )

    def test_containers_and_fixture_items_are_excluded(self):
        """sequence, loop and form_base are not candidates, and the items
        that need a fixture are listed as such."""
        found = {i['item_type'] for i in self.found['items']}
        for item_type in ('sequence', 'loop', 'form_base'):
            self.assertNotIn(item_type, found)
        for item_type in discovery.FIXTURE_ITEMS:
            self.assertNotIn(item_type, found)
            self.assertIn(item_type, self.found['excluded'])

    def test_items_are_sorted(self):
        """The item list is in alphabetical order, so that the report is
        stable."""
        types = [i['item_type'] for i in self.found['items']]
        self.assertEqual(types, sorted(types))

    def test_discover_does_not_import_a_backend(self):
        """Reading the backend list does not import a backend, in a fresh
        interpreter.

        Building the items is a different matter, and deliberately so: an
        item's module may import whatever it needs (quest_staircase_init
        imports psychopy at module level). That is exactly why the plan
        runs discovery in a child process, where a crash on import cannot
        take the orchestrator down.
        """
        import subprocess

        code = (
            'import sys; '
            'from libopensesame.diagnostics import discovery; '
            'names = discovery.backend_names(); '
            'assert len(names) >= 3; '
            'print([m for m in ("pygame", "psychopy", "expyriment") '
            '       if m in sys.modules])'
        )
        result = subprocess.run(
            [sys.executable, '-c', code],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr[-2000:])
        self.assertEqual(result.stdout.strip().splitlines()[-1], '[]')

    def test_discover_items_reports_problems(self):
        """An item type that cannot be built is reported as a problem, not
        raised, and with the missing dependency when there is one."""

        class FakeItems:
            built_in_types: ClassVar = [
                'notepad',
                'keyboard_response',
                'broken',
                'no_attr',
            ]

            def __init__(self):
                self.deleted = []

            def new(self, item_type, name, allow_rename):
                if item_type == 'broken':
                    raise ModuleNotFoundError("No module named 'nope'", name='nope')
                if item_type == 'keyboard_response':
                    raise RuntimeError('boom')
                if item_type == 'no_attr':
                    return _NoAttrItem()
                return _FakeItem()

            def __delitem__(self, name):
                self.deleted.append(name)

        class _FakeItem:
            # The fake opts in, like a real item would
            auto_diagnostics: ClassVar = True

        class _NoAttrItem:
            # Does not opt in: not included, and still removed from the
            # experiment afterwards
            pass

        class FakePluginManager:
            def __iter__(self):
                return iter(())

        class FakeExperiment:
            items = FakeItems()
            plugin_manager = FakePluginManager()

        specs, problems = discover_items(FakeExperiment())
        self.assertEqual([s.item_type for s in specs], ['notepad'])
        self.assertEqual(
            problems,
            [
                {
                    'item_type': 'broken',
                    'type': 'missing_dependency',
                    'missing_dependency': 'nope',
                    'message': "No module named 'nope'",
                },
                {
                    'item_type': 'keyboard_response',
                    'type': 'exception',
                    'missing_dependency': None,
                    'message': 'RuntimeError: boom',
                },
            ],
        )
        # Built items are removed from the experiment again, also the one
        # that did not opt in
        self.assertEqual(
            sorted(FakeExperiment.items.deleted),
            ['discover_no_attr', 'discover_notepad'],
        )

    def test_discover_items_with_a_subset(self):
        """Only the requested item types are considered."""
        from libopensesame.experiment import experiment

        specs, problems = discover_items(
            experiment(string=None), ['notepad', 'sketchpad']
        )
        self.assertEqual(sorted(s.item_type for s in specs), ['notepad', 'sketchpad'])
        self.assertEqual(problems, [])

    def test_spec_is_frozen(self):
        """ItemSpec is a value object."""
        spec = ItemSpec('a', {}, None)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            spec.item_type = 'b'


if __name__ == '__main__':
    unittest.main()
