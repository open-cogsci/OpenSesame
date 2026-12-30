"""
This file is part of openexp.

openexp is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

openexp is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with openexp.  If not, see <http://www.gnu.org/licenses/>.
"""

from libopensesame.exceptions import OSException
from qtpy import QtWidgets, QtGui
from libqtopensesame.misc.translate import translation_context
from libopensesame.misc import snake_case
from libqtopensesame.dialogs.text_input import TextInput

_ = translation_context('sketchpad', category='item')


class BaseElement:
    """A base class for the sketchpad-element GUIs."""

    def __init__(self, sketchpad, string=None, properties=None):
        """Constructor.

        Parameters
        ----------
        sketchpad
            A sketchpad object.
        type
            sketchpad
        string : str, unicode, NoneType, optional
            An element-definition string.
        properties : dict, NoneType, optional
            A dictionary with element properties. If a dictionary is provided,
            the string keyword is ignored, and a definition string is created
            from the properties dict.
        """
        if properties is not None:
            string = f'draw {snake_case(self.__class__.__name__)}'
            for var, val in properties.items():
                string += f' {var}="{val}"'
        super(base_element, self).__init__(sketchpad, string)
        self.selected = False
        self.highlighted = False
        self.graphics_item = None

    @property
    def main_window(self):
        return self.experiment.main_window

    @property
    def theme(self):
        return self.experiment.main_window.theme

    def draw(self):
        """Draw this element, without redrawing the entire sketchpad."""
        self.graphics_item = super(base_element, self).draw()
        self.graphics_item.element = self
        self.graphics_item.setToolTip(self.to_string())
        self.update()

    def move(self, dx=0, dy=0):
        """Moves the element position.

        Parameters
        ----------
        dx, optional
            The horizontal movement.
        dy, optional
            The vertical movement.
        """
        for var, val in self.properties.items():
            if var in ['x', 'x1', 'x2'] and isinstance(
                self.properties[var], (int, float)
            ):
                self.properties[var] += dx
            if var in ['y', 'y1', 'y2'] and isinstance(
                self.properties[var], (int, float)
            ):
                self.properties[var] += dy

    def set_pos(self, x=0, y=0):
        """Sets the element position.

        Parameters
        ----------
        x, optional
            The horizontal position.
        y, optional
            The vertical position.
        """
        self.properties['x'] = x
        self.properties['y'] = y

    def get_pos(self):
        """Gets the element position.

        Returns
        -------
        tuple
            An (x,y) tuple.
        """
        if 'x' in self.properties:
            return self.properties['x'], self.properties['y']
        return self.properties['x1'], self.properties['y1']

    def update(self):
        """Redraws this element."""
        if self.graphics_item is None:
            # Sometimes update is called before draw, and the graphics_item
            # doesn't exist yet.
            return
        if self.highlighted:
            self.graphics_item.setGraphicsEffect(self.highlighted_effect())
        elif self.selected:
            self.graphics_item.setGraphicsEffect(self.selected_effect())
        else:
            self.graphics_item.setGraphicsEffect(None)

    def highlight(self, highlighted=True):
        """Sets the highlight status of the element and redraws.

        Parameters
        ----------
        highlighted
            A bool indicating the highlight status.
        """
        self.highlighted = highlighted
        self.update()

    def select(self, selected=True):
        """Sets the selected status of the element and redraws.

        Parameters
        ----------
        selected
            A bool indicating the selected status.
        """
        self.selected = selected
        self.update()

    def selected_effect(self):
        """Creates the selected effect.

        Returns
        -------
        A QGraphicsEffect object.
        """
        effect = QtWidgets.QGraphicsDropShadowEffect()
        effect.setColor(QtGui.QColor('#00FF00'))
        effect.setBlurRadius(32)
        effect.setOffset(8, 8)
        return effect

    def highlighted_effect(self):
        """Creates the highlighted effect.

        Returns
        -------
        A QGraphicsEffect object.
        """
        effect = QtWidgets.QGraphicsOpacityEffect()
        return effect

    def get_property(self, name, _type=str, fallback=None):
        """Gets an element property.

        Parameters
        ----------
        name
            The property name.
        _type, optional
            The property type.
        fallback, optional
            A fallback value, in case the value cannot be cast to the requested
            type.

        Returns
        -------
        The property in the specified type, or None if the property doesn't
        exist.
        """
        properties = self.eval_properties()
        if name not in properties:
            return None
        val = properties[name]
        if _type == str:
            return str(val)
        if _type == int:
            try:
                return int(val)
            except ValueError:
                return fallback
        if _type == float:
            try:
                return float(val)
            except ValueError:
                return fallback
        if _type == bool:
            if isinstance(val, str):
                if val in ('yes', '1'):
                    return True
                if val in ('no', '0'):
                    return False
                return fallback
            return bool(val)
        raise TypeError(f'{name} should be {_type} not {type(val)}')

    def set_property(self, name, val, yes_no=False):
        """Sets an element property.

        Parameters
        ----------
        name
            The property name.
        val
            The property value.
        yes_no, optional
            Indicates whether the value should be treated as a bool and recoded
            to yes/ no.
        """
        print(name, val, yes_no)
        if name not in self.properties:
            return None
        if yes_no:
            if val:
                val = 'yes'
            else:
                val = 'no'
        self.properties[name] = val

    def script_validator(self, s):
        """Validates an element script.

        Parameters
        ----------
        s : str
            An element script.

        Returns
        -------
        bool
            True if the script is valid, False otherwise.
        """
        return '\n' not in s

    def show_script_edit_dialog(self):
        """Shows the script-edit dialog."""
        old_string = self.to_string()
        string = TextInput(
            self.sketchpad._edit_widget,
            msg=_('Element script'),
            content=self.to_string(),
            validator=self.script_validator,
        ).get_input()
        if string is None:
            return
        try:
            self.from_string(string)
        except OSException as e:
            self.main_window.notify(e)
            self.from_string(old_string)
            return
        self.sketchpad.draw()

    def show_context_menu(self, pos=None):
        """Shows a context menu for the element.

        Parameters
        ----------
        pos : QPoint or None
        """
        from libqtopensesame._input.popup_menu import popup_menu

        pm = popup_menu(
            self.main_window,
            [
                (1, _('Raise to front'), 'go-top'),
                (2, _('Lower to bottom'), 'go-bottom'),
                (3, _('Specify polar coordinates'), 'accessories-calculator'),
                (4, _('Duplicate'), 'edit-copy'),
                (7, _('Delete'), 'edit-delete'),
            ],
        )
        resp = pm.show()
        if resp is None:
            return
        editor = self.sketchpad.canvas.editor
        if resp == 1:
            editor.raise_to_front()
            return
        elif resp == 2:
            editor.lower_to_bottom()
            return
        elif resp == 3:
            self.show_polar_coordinates_dialog()
        elif resp == 4:
            editor.duplicate()
            return
        elif resp == 7:
            # The deletion is routed through the editor, so that its
            # references to the element (hover, operation in progress) are
            # cleared before the canvas is redrawn. Deleting the element
            # directly would leave the editor referring to a deleted
            # graphics item, which crashes when it is drawn.
            editor = getattr(self.sketchpad.canvas, 'editor', None)
            if editor is not None and self.selected:
                editor.remove_selection()
                return
            self.sketchpad.remove_elements([self])
        self.sketchpad.draw()

    @classmethod
    def mouse_press(cls, sketchpad, pos):
        """A static method that processes mouse clicks and returns an element
        object when one has been created.

        Parameters
        ----------
        sketchpad
            A sketchpad object.
        pos
            An (x,y) tuple with mouse-click coordinates.

        Returns
        -------
        An element object, or None if no element was created.
        """
        return None

    @classmethod
    def mouse_release(cls, sketchpad, pos):
        """A static method that processes mouse releases and returns an
        element object when one has been created.

        Parameters
        ----------
        sketchpad
            A sketchpad object.
        pos
            An (x,y) tuple with mouse-release coordinates.

        Returns
        -------
        An element object, or None if no element was created.
        """
        pass

    @classmethod
    def mouse_move(cls, sketchpad, pos):
        """A static method that processes mouse moves, and gives elements the
        opportunity to update their preview.

        Parameters
        ----------
        sketchpad
            A sketchpad object.
        pos
            An (x,y) tuple with mousecoordinates.
        """
        pass

    @classmethod
    def reset(cls, sketchpad):

        pass

    @staticmethod
    def requires_text():
        """Indicates whether the element requires text settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_name():
        """Indicates whether the element requires name settings.

        Returns
        -------
        bool
        """
        return True

    @staticmethod
    def requires_penwidth():
        """Indicates whether the element requires penwidth settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_color():
        """Indicates whether the element requires color settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_arrow_head_width():
        """Indicates whether the element requires arrow_head_width settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_arrow_body_width():
        """Indicates whether the element requires arrow_body_width settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_arrow_body_length():
        """Indicates whether the element requires arrow_body_length settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_scale():
        """Indicates whether the element requires scale settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_rotation():
        """Indicates whether the element requires rotation settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_fill():
        """Indicates whether the element requires fill settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_center():
        """Indicates whether the element requires center settings.

        Returns
        -------
        bool
        """
        return False

    @staticmethod
    def requires_show_if():
        """Indicates whether the element requires show-if settings.

        Returns
        -------
        bool
        """
        return True

    @staticmethod
    def cursor():
        """Indicates which cursor should be shown when the element tool is
        selected.

        Returns
        -------
        int
            A Qt::CursorShape value
        """
        return 'cursor-pencil', 3, 28

    def show_polar_coordinates_dialog(self):
        """The dialog for calculating cartesian coordinates from polar
        coordinates.
        """
        from libqtopensesame.dialogs.polar_coordinates import polar_coordinates

        d = polar_coordinates(self.sketchpad._edit_widget)
        xy = d.get_xy()
        if xy is None:
            return
        self.properties.update({'x': xy[0], 'y': xy[1]})
        self.sketchpad.draw()


# Alias for backwards compatibility
base_element = BaseElement
