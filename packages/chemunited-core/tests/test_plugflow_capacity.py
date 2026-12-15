"""Capacity of plug-flow components (loop, flow reactor)."""

import math

import pytest

from chemunited_core.components import PlugFlowComponentData, PlugFlowMode


def _component(**kwargs) -> PlugFlowComponentData:
    return PlugFlowComponentData.from_mode(PlugFlowMode(name="Loop", **kwargs))


def test_capacity_from_geometry():
    loop = _component(length="2000 mm", diameter="0.25 mm")
    expected = math.pi * 0.25e-3**2 / 4 * 2.0
    assert loop.capacity == pytest.approx(expected)


def test_fixed_volume_overrides_geometry():
    loop = _component(length="2000 mm", diameter="0.25 mm", fixed_volume="141 ul")
    assert loop.capacity == pytest.approx(141e-9)


def test_default_content_fills_the_fixed_volume():
    loop = _component(fixed_volume="141 ul")
    loop.apply_air_defaults()
    assert sum(segment.volume for segment in loop.content) == pytest.approx(141e-9)
