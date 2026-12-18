"""Tests of the extension of the historical steel end-use split into the future."""

from types import SimpleNamespace

import flodym as fd
import numpy as np

from remind_mfa.steel.steel_model import SteelModel

H = fd.Dimension(name="Historical Time", letter="h", items=[2020, 2021])
T = fd.Dimension(name="Time", letter="t", items=[2020, 2021, 2022, 2023])
R = fd.Dimension(name="Region", letter="r", items=["poor", "rich", "stagnant"])
U = fd.Dimension(name="End Use", letter="u", items=["Buildings", "Machinery"])
DIMS = fd.DimensionSet(dim_list=[H, T, R, U])
LIMIT = 60000.0

# GDP per capita: "poor" is halfway to the limit in log space in 2022 and reaches it in 2023,
# "rich" is above the limit, "stagnant" stays at its last historical value.
GDPPC = np.array(
    [
        [6000.0, 60000.0, 10000.0],
        [6000.0, 70000.0, 10000.0],
        [6000.0 * np.sqrt(10.0), 80000.0, 10000.0],
        [6000.0 * 10.0, 90000.0, 10000.0],
    ]
)
HIST_SPLIT = np.array(
    [
        [[0.8, 0.2], [0.5, 0.5], [0.7, 0.3]],
        [[0.8, 0.2], [0.5, 0.5], [0.7, 0.3]],
    ]
)
LIMIT_SPLIT = np.array([0.4, 0.6])


def run_calc_end_use_split() -> np.ndarray:
    parameters = {
        "gdppc": fd.Parameter(dims=DIMS["t", "r"], values=GDPPC.copy()),
        "end_use_split": fd.Parameter(dims=DIMS["h", "r", "u"], values=HIST_SPLIT.copy()),
        "end_use_split_limit": fd.Parameter(dims=DIMS["u",], values=LIMIT_SPLIT.copy()),
    }
    model = SimpleNamespace(dims=DIMS, parameters=parameters, end_use_split_gdppc_limit=LIMIT)
    SteelModel.calc_end_use_split(model)
    split = parameters["end_use_split"]
    assert split.dims.letters == ("t", "r", "u")
    return split.values


def test_history_kept_and_shares_sum_to_one():
    split = run_calc_end_use_split()
    np.testing.assert_allclose(split[:2], HIST_SPLIT)
    np.testing.assert_allclose(split.sum(axis=-1), 1.0)


def test_convergence_linear_in_log_gdppc():
    split = run_calc_end_use_split()
    poor = split[:, 0, :]
    np.testing.assert_allclose(poor[2], 0.5 * (HIST_SPLIT[-1, 0] + LIMIT_SPLIT))
    np.testing.assert_allclose(poor[3], LIMIT_SPLIT)


def test_regions_above_limit_or_without_growth_keep_their_split():
    split = run_calc_end_use_split()
    for i_region in (1, 2):
        np.testing.assert_allclose(
            split[2:, i_region, :], np.tile(HIST_SPLIT[-1, i_region], (2, 1))
        )
