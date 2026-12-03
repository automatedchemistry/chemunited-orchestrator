from __future__ import annotations

from typing import cast

from PySide6.QtWidgets import QWidget

from chemunited.shared.widgets.qt_widgets import SpinBox

from .base_card import BaseFieldCard

_INT_MIN = -(2**31)
_INT_MAX = 2**31 - 1


class IntFieldCard(BaseFieldCard):
    """Card for `int` fields. Extracts Ge/Le bounds from field metadata."""

    def _type_badge(self) -> str:
        return "int"

    def _build_input(self) -> QWidget:
        self._spinbox = SpinBox()
        self._spinbox.setRange(_INT_MIN, _INT_MAX)
        self._apply_bounds()
        self._spinbox.valueChanged.connect(lambda _: self._clear_error())
        return self._spinbox

    def _apply_bounds(self) -> None:
        try:
            from annotated_types import Ge, Le
        except ImportError:
            return

        for constraint in self._field_info.metadata or []:
            if isinstance(constraint, Ge):
                minimum = constraint.ge
                if isinstance(minimum, (int, float)):
                    self._spinbox.setMinimum(int(minimum))
            elif isinstance(constraint, Le):
                maximum = constraint.le
                if isinstance(maximum, (int, float)):
                    self._spinbox.setMaximum(int(maximum))

    def get_value(self) -> int:
        return self._spinbox.value()

    def set_value(self, value) -> None:
        self._spinbox.setValue(int(value))

    def validate(self) -> bool:
        value = self._spinbox.value()

        try:
            from annotated_types import Ge, Le
        except ImportError:
            self._mark_valid()
            return True

        for constraint in self._field_info.metadata or []:
            if isinstance(constraint, Ge) and value < cast(int, constraint.ge):
                self._set_error(f"Value must be \u2265 {constraint.ge}")
                return False
            if isinstance(constraint, Le) and value > cast(int, constraint.le):
                self._set_error(f"Value must be \u2264 {constraint.le}")
                return False

        self._mark_valid()
        return True
