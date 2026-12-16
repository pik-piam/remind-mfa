"""Tests for targets that blend regional parameter values with their weighted global mean."""

import flodym as fd
import numpy as np

from remind_mfa.common.common_model import CommonModel

H = fd.Dimension(name="Historical Time", letter="h", items=[2021, 2022])
T = fd.Dimension(name="Time", letter="t", items=[2021, 2022, 2023])
R = fd.Dimension(name="Region", letter="r", items=["A", "B", "C"])
S = fd.Dimension(name="Structure", letter="s", items=["x", "y"])
DIMS = fd.DimensionSet(dim_list=[H, T, R, S])


def make_model(parameters: dict[str, fd.Parameter]) -> CommonModel:
    """Model with the given dimensions and parameters, without reading any data."""
    model = CommonModel.__new__(CommonModel)
    model.dims = DIMS
    model.parameters = parameters
    return model


def make_split() -> fd.Parameter:
    """Split over structures, varying in time; regions differ in the last historical year."""
    split = fd.Parameter(dims=DIMS["h", "r", "s"], name="split")
    split.values[0, ...] = 0.5
    split.values[1, ...] = [[0.2, 0.8], [0.6, 0.4], [0.9, 0.1]]
    return split


def make_weights() -> fd.FlodymArray:
    """Regional weights over time, with only the last historical year (2022) relevant."""
    weights = fd.FlodymArray(dims=DIMS["t", "r"])
    weights.values[...] = 100.0
    weights.values[1, :] = [1.0, 3.0, 0.0]
    return weights


def make_global_share() -> fd.FlodymArray:
    global_share = fd.FlodymArray(dims=DIMS["r",])
    global_share.values[...] = [0.0, 1.0, 0.5]
    return global_share


def test_target_blends_regional_values_with_weighted_global_mean():
    model = make_model({"split": make_split()})

    target = model.add_global_mean_target("split", make_weights(), make_global_share())

    # weighted mean of the last historical year: (1 * [0.2, 0.8] + 3 * [0.6, 0.4]) / 4
    global_mean = np.array([0.5, 0.5])
    expected = np.array(
        [[0.2, 0.8], global_mean, 0.5 * global_mean + 0.5 * np.array([0.9, 0.1])]
    )
    assert target.dims.letters == ("r", "s")
    np.testing.assert_allclose(target.values, expected)
    # splits still sum to one, as the weights do not depend on the split dimension
    np.testing.assert_allclose(target.sum_over("s").values, 1.0)


def test_target_is_stored_under_default_or_given_name():
    model = make_model({"split": make_split()})

    default = model.add_global_mean_target("split", make_weights(), make_global_share())
    custom = model.add_global_mean_target(
        "split", make_weights(), make_global_share(), target_name="split_limit"
    )

    assert model.parameters["split_target"] is default
    assert default.name == "split_target"
    assert model.parameters["split_limit"] is custom
    assert custom.name == "split_limit"


def test_at_last_historical_year_keeps_arrays_without_time():
    model = make_model({})
    static = fd.FlodymArray(dims=DIMS["r",])

    assert model.at_last_historical_year(static) is static
    assert model.at_last_historical_year(make_weights()).dims.letters == ("r",)
