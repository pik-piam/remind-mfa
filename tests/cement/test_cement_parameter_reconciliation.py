"""Tests for the reconciliation algorithm of `CementParameterReconciliation` on a toy model."""

import math
from statistics import NormalDist
from typing import Callable

import flodym as fd
import numpy as np
import pytest

from remind_mfa.cement.cement_parameter_reconciliation import (
    CementParameterReconciliation,
    log_std_from_factor,
    log_std_from_ratio_factor,
    log_std_from_relative_std,
    log_std_from_share_bounds,
    log_std_from_bounds,
)

REGION_DIM = fd.Dimension(name="Region", letter="r", items=["R1", "R2"])
SPLIT_DIM = fd.Dimension(name="Split", letter="s", items=["A", "B", "C"])


class ToyReconciliation(CementParameterReconciliation):
    """Reconciliation of the toy models td = a * share_A * fixed and bu = c (per region).

    With `linear=True`, the split is left out (td = a * fixed), so the problem is linear in
    log space.
    """

    _normalization_dims = {"split": "Split"}

    def __init__(
        self,
        prms: dict[str, fd.Parameter],
        estimates: dict[str, fd.FlodymArray],
        output_dims_are_independent: bool,
        linear: bool = False,
    ):
        self.linear = linear
        self.toy_estimates = estimates
        self.init_parameters(prms, output_dims_are_independent)

    def uncertainty_estimates(self) -> dict[str, fd.FlodymArray]:
        return self.toy_estimates

    def calc_top_down_stock(self, prm: dict[str, fd.FlodymArray]) -> fd.FlodymArray:
        td = prm["a"] * prm["fixed"]
        if not self.linear:
            td = td * prm["split"].get_shares_over("s")[{"s": "A"}]
        return td

    def calc_bottom_up_stock(self, prm: dict[str, fd.FlodymArray]) -> fd.FlodymArray:
        return prm["c"] * 1.0


def make_prms(split_scale: float = 1.0) -> dict[str, fd.Parameter]:
    region_dims = fd.DimensionSet(dim_list=[REGION_DIM])
    split_dims = fd.DimensionSet(dim_list=[REGION_DIM, SPLIT_DIM])
    split_values = np.array([[0.5, 0.3, 0.2], [0.2, 0.5, 0.3]]) * split_scale
    return {
        "a": fd.Parameter(dims=region_dims, values=np.array([2.0, 3.0]), name="a"),
        "c": fd.Parameter(dims=region_dims, values=np.array([1.5, 0.4]), name="c"),
        "fixed": fd.Parameter(dims=region_dims, values=np.array([1.0, 1.2]), name="fixed"),
        "split": fd.Parameter(dims=split_dims, values=split_values, name="split"),
    }


REL_STD_A, REL_STD_C, REL_STD_SPLIT = 0.2, 0.1, 0.5
REL_STDS: dict[str, fd.FlodymArray] = dict(
    a=log_std_from_relative_std(REL_STD_A),
    c=log_std_from_relative_std(REL_STD_C),
    fixed=log_std_from_relative_std(0.0),
    split=log_std_from_relative_std(REL_STD_SPLIT),
)
SOLVER_SETTINGS = {"max_iter": 50, "tol_r": 1e-8, "tol_step": 1e-8}
# log-space variances of lognormal parameters
VAR_A, VAR_C, VAR_SPLIT = (np.log1p(v**2) for v in (REL_STD_A, REL_STD_C, REL_STD_SPLIT))


def mismatch(rec: ToyReconciliation, prms: dict[str, fd.Parameter]) -> np.ndarray:
    return rec.calc_residual(rec.calc_top_down_stock(prms), rec.calc_bottom_up_stock(prms)).values


@pytest.mark.parametrize("output_dims_are_independent", [True, False])
def test_linear_case_matches_closed_form(output_dims_are_independent: bool):
    """In log space, td = a * fixed, bu = c is linear: the optimum is known analytically."""
    prms = make_prms()
    rec = ToyReconciliation(prms, REL_STDS, output_dims_are_independent, linear=True)
    residual = mismatch(rec, prms)

    out = rec.correct_parameters(**SOLVER_SETTINGS)

    expected_delta_a = -VAR_A * residual / (VAR_A + VAR_C)
    expected_delta_c = VAR_C * residual / (VAR_A + VAR_C)
    np.testing.assert_allclose(np.log(out["a"].values / prms["a"].values), expected_delta_a)
    np.testing.assert_allclose(np.log(out["c"].values / prms["c"].values), expected_delta_c)
    np.testing.assert_allclose(out["fixed"].values, prms["fixed"].values)


@pytest.mark.parametrize("output_dims_are_independent", [True, False])
def test_nonlinear_case_reaches_constrained_optimum(output_dims_are_independent: bool):
    """The solution satisfies the constraint, keeps fixed parameters and normalized splits,
    and fulfills the optimality condition δ_p = -σ_p² J_pᵀ λ per region, with J_a = 1,
    J_c = -1 and J_split = 1[k = A] - share_k evaluated at the solution. The split condition
    is checked via differences between items, as the normalization shifts δ_split by a
    constant per region."""
    prms = make_prms()
    rec = ToyReconciliation(prms, REL_STDS, output_dims_are_independent)

    out = rec.correct_parameters(**SOLVER_SETTINGS)

    np.testing.assert_allclose(mismatch(rec, out), 0.0, atol=1e-10)
    np.testing.assert_allclose(out["fixed"].values, prms["fixed"].values)
    np.testing.assert_allclose(out["split"].sum_over("s").values, 1.0)
    delta_a = np.log(out["a"].values / prms["a"].values)
    delta_c = np.log(out["c"].values / prms["c"].values)
    lagrange_multipliers = -delta_a / VAR_A
    np.testing.assert_allclose(delta_c / VAR_C, lagrange_multipliers, rtol=1e-6)
    delta_split = np.log(out["split"].values / prms["split"].values)
    jacobian_split = np.eye(3)[0] - out["split"].values
    np.testing.assert_allclose(
        np.diff(delta_split, axis=1) / VAR_SPLIT,
        -lagrange_multipliers[:, np.newaxis] * np.diff(jacobian_split, axis=1),
        rtol=1e-5,
    )


def test_stored_delta_rebuilds_output_parameters():
    """The stored log-corrections match the closed-form optimum of the linear case, and the
    corrected parameters can be rebuilt from them and the input parameters."""
    prms = make_prms()
    rec = ToyReconciliation(prms, REL_STDS, output_dims_are_independent=True, linear=True)
    residual = mismatch(rec, prms)

    out = rec.correct_parameters(**SOLVER_SETTINGS)

    np.testing.assert_allclose(rec.delta["a"].values, -VAR_A * residual / (VAR_A + VAR_C))
    assert rec.delta["a"].dims.letters == ("r",)
    assert "fixed" not in rec.delta
    rebuilt = rec.calc_corrected_parameters(rec.delta)
    for prm_name in out:
        np.testing.assert_allclose(rebuilt[prm_name].values, out[prm_name].values)


def test_stored_delta_restores_solution_in_new_reconciliation():
    """Applying the stored log-corrections in a new reconciliation (as done with a cached result)
    restores the corrected parameters, including the normalized split, and their mismatch."""
    rec = ToyReconciliation(make_prms(), REL_STDS, output_dims_are_independent=True)
    out = rec.correct_parameters(**SOLVER_SETTINGS)

    rec_restored = ToyReconciliation(make_prms(), REL_STDS, output_dims_are_independent=True)
    restored = rec_restored.calc_corrected_parameters(rec.delta)

    for prm_name in out:
        np.testing.assert_allclose(restored[prm_name].values, out[prm_name].values)
    restored_mismatch = rec_restored.calc_mismatch(restored, label="restored")
    assert restored_mismatch == pytest.approx(rec.final_mismatch)


def test_split_scaling_does_not_change_result():
    """The models only see shares, so scaling the input split must not change the result."""
    rec = ToyReconciliation(make_prms(), REL_STDS, output_dims_are_independent=True)
    rec_scaled = ToyReconciliation(make_prms(split_scale=3.0), REL_STDS, True)

    out = rec.correct_parameters(**SOLVER_SETTINGS)
    out_scaled = rec_scaled.correct_parameters(**SOLVER_SETTINGS)

    for prm_name in out:
        np.testing.assert_allclose(out_scaled[prm_name].values, out[prm_name].values, rtol=1e-6)


def test_no_uncertain_parameter_raises():
    estimates = {
        prm_name: log_std_from_relative_std(0.0) for prm_name in ("a", "c", "fixed", "split")
    }
    rec = ToyReconciliation(make_prms(), estimates, output_dims_are_independent=True)

    with pytest.raises(ValueError, match="singular"):
        rec.correct_parameters(**SOLVER_SETTINGS)


def as_float(sigma: fd.FlodymArray) -> float:
    return float(sigma.values)


def test_relative_std_matches_lognormal_variance():
    assert as_float(log_std_from_relative_std(0.3)) ** 2 == pytest.approx(np.log1p(0.3**2))


@pytest.mark.parametrize("confidence, z", [(0.9, 1.6448536), (0.95, 1.9599640)])
def test_factor_contains_confidence_mass(confidence: float, z: float):
    """The range [θ/k, θ·k] holds the stated probability mass of the lognormal prior."""
    factor = 1.5
    sigma = as_float(log_std_from_factor(factor, confidence=confidence))

    assert sigma * z == pytest.approx(math.log(factor))
    prior = NormalDist(0.0, sigma)
    mass = prior.cdf(math.log(factor)) - prior.cdf(-math.log(factor))
    assert mass == pytest.approx(confidence)


def test_bounds_equal_factor():
    sigma = as_float(log_std_from_bounds(0.10, 0.15))

    assert sigma == pytest.approx(as_float(log_std_from_factor(1.5**0.5)))


def test_ratio_factor_applies_to_log_ratio_of_two_items():
    """With σ per item, the log-ratio of two items has standard deviation σ √2, so the ratio
    lies within [r/k, r·k] with the stated confidence."""
    factor = 2.0
    sigma_ratio = as_float(log_std_from_ratio_factor(factor)) * math.sqrt(2.0)
    prior = NormalDist(0.0, sigma_ratio)
    mass = prior.cdf(math.log(factor)) - prior.cdf(-math.log(factor))
    assert mass == pytest.approx(0.9)


def test_share_bounds_are_symmetric_and_equal_ratio_factor():
    sigma = as_float(log_std_from_share_bounds(0.6, 0.8))

    assert sigma == pytest.approx(as_float(log_std_from_share_bounds(0.2, 0.4)))
    assert sigma == pytest.approx(as_float(log_std_from_ratio_factor(math.sqrt(4.0 / 1.5))))


REGION_DIMS = fd.DimensionSet(dim_list=[REGION_DIM])


def region_array(values: list[float]) -> fd.FlodymArray:
    return fd.FlodymArray(dims=REGION_DIMS, values=np.array(values))


def test_bounds_accept_flodym_arrays():
    sigma = log_std_from_bounds(region_array([1.0, 2.0]), region_array([1.5, 6.0]))

    assert sigma.dims.letters == ("r",)
    np.testing.assert_allclose(sigma.values, np.log([1.5, 3.0]) / (2 * NormalDist().inv_cdf(0.95)))


def test_share_bounds_accept_flodym_arrays():
    sigma = log_std_from_share_bounds(region_array([0.6, 0.6]), region_array([0.8, 0.9]))

    assert sigma.dims.letters == ("r",)
    np.testing.assert_allclose(
        sigma.values,
        [
            as_float(log_std_from_share_bounds(0.6, 0.8)),
            as_float(log_std_from_share_bounds(0.6, 0.9)),
        ],
    )


@pytest.mark.parametrize("bounds_function", [log_std_from_bounds, log_std_from_share_bounds])
def test_bounds_with_different_dims_raise(bounds_function: Callable[..., fd.FlodymArray]):
    with pytest.raises(ValueError, match="same dimensions"):
        bounds_function(0.5, region_array([0.8, 0.9]))


@pytest.mark.parametrize(
    "make_estimate",
    [
        lambda: log_std_from_relative_std(-0.1),
        lambda: log_std_from_factor(0.9),
        lambda: log_std_from_factor(1.5, confidence=1.0),
        lambda: log_std_from_factor(1.5, confidence=0.0),
        lambda: log_std_from_bounds(0.0, 1.0),
        lambda: log_std_from_bounds(2.0, 1.0),
        lambda: log_std_from_ratio_factor(0.5),
        lambda: log_std_from_share_bounds(0.0, 0.5),
        lambda: log_std_from_share_bounds(0.5, 1.0),
        lambda: log_std_from_share_bounds(0.8, 0.6),
    ],
)
def test_invalid_estimates_raise(make_estimate):
    with pytest.raises(ValueError):
        make_estimate()


def test_equivalent_estimates_give_same_result():
    """Estimates that convert to the same σ as the relative standard deviations reproduce the
    reconciliation result."""
    sigma_a, sigma_c, sigma_split = (math.sqrt(var) for var in (VAR_A, VAR_C, VAR_SPLIT))
    z = NormalDist().inv_cdf(0.5 + 0.9 / 2)
    estimates: dict[str, fd.FlodymArray] = {
        "a": log_std_from_bounds(1.0, math.exp(2.0 * z * sigma_a)),
        "c": log_std_from_factor(math.exp(z * sigma_c)),
        "fixed": log_std_from_relative_std(0.0),
        "split": log_std_from_ratio_factor(math.exp(z * math.sqrt(2.0) * sigma_split)),
    }
    rec = ToyReconciliation(make_prms(), REL_STDS, output_dims_are_independent=True)
    rec_estimates = ToyReconciliation(make_prms(), estimates, output_dims_are_independent=True)

    out = rec.correct_parameters(**SOLVER_SETTINGS)
    out_estimates = rec_estimates.correct_parameters(**SOLVER_SETTINGS)

    for prm_name in out:
        np.testing.assert_allclose(out_estimates[prm_name].values, out[prm_name].values)


def test_missing_estimate_raises():
    estimates = {prm_name: estimate for prm_name, estimate in REL_STDS.items() if prm_name != "c"}
    with pytest.raises(ValueError, match=r"missing for \['c'\]"):
        ToyReconciliation(make_prms(), estimates, output_dims_are_independent=True)
