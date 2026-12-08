"""Tests of the clean-up and checks of the variables exported to mrindustry."""

import flodym as fd
import numpy as np
import pytest

from remind_mfa.common.common_export import CommonDataExporter

T = fd.Dimension(name="Time", letter="t", items=[2023, 2024])
R = fd.Dimension(name="Region", letter="r", items=["A", "B"])
DIMS = fd.DimensionSet(dim_list=[T, R])


def test_negative_round_off_is_set_to_zero():
    array = fd.FlodymArray(dims=DIMS, values=np.array([[1e9, -1e-8], [5.0, 0.0]]))

    cleaned = CommonDataExporter._zero_round_off(array)

    np.testing.assert_array_equal(cleaned.values, [[1e9, 0.0], [5.0, 0.0]])
    CommonDataExporter._check_mrindustry_values("steel_production", cleaned)


def test_negative_values_beyond_round_off_are_reported():
    array = fd.FlodymArray(dims=DIMS, values=np.array([[1e9, -1.0], [5.0, 0.0]]))

    cleaned = CommonDataExporter._zero_round_off(array)

    with pytest.raises(ValueError, match="1 negative values"):
        CommonDataExporter._check_mrindustry_values("steel_production", cleaned)


def test_round_off_leaves_the_input_unchanged():
    values = np.array([[1e9, -1e-8], [5.0, 0.0]])
    array = fd.FlodymArray(dims=DIMS, values=values.copy())

    CommonDataExporter._zero_round_off(array)

    np.testing.assert_array_equal(array.values, values)
