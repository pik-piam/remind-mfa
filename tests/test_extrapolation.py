"""Tests for parameter extrapolation and blending.

Covers the contracts of `remind_mfa.common.data_blending.blend` and
`remind_mfa.common.parameter_extrapolation`, built on the same classes the scenario
CSVs are parsed into (`ExtrapolationDefinition`, `ExtrapolationScenarioParameter`).

Dimensions are kept tiny so expected values are hand-computable: history 2000-2005,
full time 2000-2010, endpoint year 2008 with a linear blend (thirds as midpoints).
"""

import logging

import numpy as np
import flodym as fd
import pytest

from remind_mfa.common.common_definition import ExtrapolationDefinition
from remind_mfa.common.data_blending import (
    BLEND_TYPES,
    PDController,
    blend,
    blend_regional_with_global_mean,
    blending_factor,
    critically_damped_blend,
)
from remind_mfa.common.parameter_extrapolation import (
    ParameterExtrapolation,
    ParameterExtrapolationManager,
)
from remind_mfa.common.scenarios import ExtrapolationScenarioParameter

H = fd.Dimension(name="Historical Time", letter="h", items=list(range(2000, 2006)))
T = fd.Dimension(name="Time", letter="t", items=list(range(2000, 2011)))
R = fd.Dimension(name="Region", letter="r", items=["A", "B"])
S = fd.Dimension(name="Structure", letter="s", items=["X", "Y", "Z"])

# blending functions that reach y_lower/y_upper exactly at the bounds
EXACT_BLEND_TYPES = [b for b in BLEND_TYPES if b not in ("sigmoid3", "sigmoid4")]
# blending functions that hold the bound values outside [x_lower, x_upper]
CLAMPED_BLEND_TYPES = [
    b for b in EXACT_BLEND_TYPES if b not in ("extrapol_sigmoid3", "extrapol_sigmoid4")
]


def dimset(*dims) -> fd.DimensionSet:
    return fd.DimensionSet(dim_list=list(dims))


def make_scn(definition: ExtrapolationDefinition, scn_dims, rows) -> ExtrapolationScenarioParameter:
    """Build a scenario parameter and apply (value, index, extras) rows like CSV rows."""
    scn = ExtrapolationScenarioParameter(definition=definition, dims=scn_dims)
    for value, index, extras in rows:
        scn.add_row(value, index, extras)
    return scn


def extrapolate(parameter, scn, parameters=None) -> fd.Parameter:
    extra = ParameterExtrapolation(
        scenario_parameter=scn, historical_time=H, extended_time=T, parameters=parameters
    )
    return extra.extrapolate(parameter, scn.definition.name)


def at(arr: fd.FlodymArray, **coords) -> float:
    """Single value at the given dim-letter coordinates."""
    values = arr[coords].values
    assert values.size == 1
    return float(values.flatten()[0])


def h_param(name="p", per_region=(10.0, 20.0)) -> fd.Parameter:
    """Parameter on (h, r), constant in time."""
    values = np.tile(np.array(per_region), (len(H.items), 1))
    return fd.Parameter(name=name, dims=dimset(H, R), values=values)


def t_param(name="p") -> fd.Parameter:
    """Parameter on (t, r) with a non-constant trajectory: 10+i / 20+i in year 2000+i."""
    ramp = np.arange(len(T.items), dtype=float)
    values = np.stack([10.0 + ramp, 20.0 + ramp], axis=1)
    return fd.Parameter(name=name, dims=dimset(T, R), values=values)


# --- A. blend / blending functions -------------------------------------------------


@pytest.mark.parametrize("blend_type", EXACT_BLEND_TYPES)
def test_blend_endpoint_exact(blend_type):
    result = blend(
        target_dims=dimset(T),
        y_lower=2.0,
        y_upper=6.0,
        x="t",
        x_lower=2002,
        x_upper=2008,
        type=blend_type,
    )
    assert at(result, t=2002) == pytest.approx(2.0)
    assert at(result, t=2008) == pytest.approx(6.0)
    within = result.values[T.items.index(2002) : T.items.index(2008) + 1]
    assert np.all(np.diff(within) >= -1e-9), "blend must be monotone between the bounds"


@pytest.mark.parametrize("blend_type", CLAMPED_BLEND_TYPES)
def test_blend_clamps_outside_range(blend_type):
    # extrapolate() relies on this: historical years must evaluate to y_lower, and
    # years after the endpoint must hold y_upper (trajectory-following).
    result = blend(
        target_dims=dimset(T),
        y_lower=2.0,
        y_upper=6.0,
        x="t",
        x_lower=2002,
        x_upper=2008,
        type=blend_type,
    )
    assert at(result, t=2000) == pytest.approx(2.0)
    assert at(result, t=2010) == pytest.approx(6.0)


def test_blend_unknown_type_raises():
    with pytest.raises(ValueError, match="Unknown blending function"):
        blending_factor(np.array([0.5]), "no_such_blend")


# --- B. baseline preparation --------------------------------------------------------


def test_baseline_preparation():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(definition, dimset(R), rows=[])  # no scenario data: constant continuation

    # h-param: history preserved, future filled with last historical value
    result = extrapolate(h_param(), scn)
    assert result.dims.letters == ("t", "r")
    np.testing.assert_allclose(result[{"t": H}].values, h_param().values)
    assert at(result, t=2010, r="A") == pytest.approx(10.0)

    # static param: time dimension added, values constant in time
    static = fd.Parameter(name="p", dims=dimset(R), values=np.array([1.5, 2.5]))
    result = extrapolate(static, scn)
    assert at(result, t=2000, r="B") == pytest.approx(2.5)
    assert at(result, t=2010, r="B") == pytest.approx(2.5)

    # t-param: returned unchanged
    result = extrapolate(t_param(), scn)
    np.testing.assert_allclose(result.values, t_param().values)


# --- C. target / factor semantics ---------------------------------------------------


def test_target_blend():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition, dimset(R), rows=[(4.0, {"Region": "A"}, {"year": 2008, "type": "target"})]
    )
    result = extrapolate(h_param(), scn)

    np.testing.assert_allclose(result[{"t": H}].values, h_param().values)  # history exact
    assert at(result, t=2006, r="A") == pytest.approx(10.0 + (4.0 - 10.0) / 3)  # linear midpoint
    assert at(result, t=2008, r="A") == pytest.approx(4.0)  # target reached
    assert at(result, t=2010, r="A") == pytest.approx(4.0)  # ... and held
    np.testing.assert_allclose(result[{"r": "B"}].values, 20.0)  # unspecified: baseline


def test_factor_scales_existing_trajectory():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition, dimset(R), rows=[(2.0, {"Region": "A"}, {"year": 2008, "type": "factor"})]
    )
    result = extrapolate(t_param(), scn)

    assert at(result, t=2005, r="A") == pytest.approx(15.0)  # history exact
    assert at(result, t=2006, r="A") == pytest.approx((1 + 1 / 3) * 16.0)  # factor 4/3
    assert at(result, t=2008, r="A") == pytest.approx(2.0 * 18.0)  # full factor on baseline
    assert at(result, t=2010, r="A") == pytest.approx(2.0 * 20.0)  # still tracks trajectory
    np.testing.assert_allclose(result[{"r": "B"}].values, t_param()[{"r": "B"}].values)


def test_target_anchors_at_last_historical():
    # for a t-param, a target ignores the pre-existing future trajectory: the blend
    # starts at the last historical value, not at the baseline of the blend year
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition, dimset(R), rows=[(30.0, {"Region": "A"}, {"year": 2008, "type": "target"})]
    )
    result = extrapolate(t_param(), scn)

    assert at(result, t=2006, r="A") == pytest.approx(15.0 + (30.0 - 15.0) / 3)  # anchor 15, not 16
    assert at(result, t=2008, r="A") == pytest.approx(30.0)
    assert at(result, t=2005, r="A") == pytest.approx(15.0)  # history untouched


# --- D. input-error paths -----------------------------------------------------------


def test_value_without_year_warns_and_keeps_baseline(caplog):
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(definition, dimset(R), rows=[(4.0, {"Region": "A"}, {})])  # no year in extra
    with caplog.at_level(logging.WARNING):
        result = extrapolate(h_param(), scn)
    assert "no effect" in caplog.text
    np.testing.assert_allclose(result[{"r": "A"}].values, 10.0)  # baseline kept


def test_year_in_history_raises():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition, dimset(R), rows=[(4.0, {"Region": "A"}, {"year": 2005, "type": "target"})]
    )
    with pytest.raises(ValueError, match="last historical year"):
        extrapolate(h_param(), scn)


def test_type_resolution_errors():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))

    scn = make_scn(definition, dimset(R), rows=[(4.0, {"Region": "A"}, {"year": 2008})])
    with pytest.raises(ValueError, match="no extrapolation type"):
        extrapolate(h_param(), scn)

    scn = make_scn(
        definition, dimset(R), rows=[(4.0, {"Region": "A"}, {"year": 2008, "type": "trend"})]
    )
    with pytest.raises(ValueError, match="invalid extrapolation type"):
        extrapolate(h_param(), scn)


# --- E. parameter-valued endpoints and manager orchestration ------------------------


def test_reference_endpoint_tracks_parameter():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition, dimset(R), rows=[("ref", {"Region": "A"}, {"year": 2008, "type": "target"})]
    )
    ref = t_param(name="ref")
    result = extrapolate(h_param(), scn, parameters={"ref": ref})

    # from the endpoint year on, the entry follows the referenced trajectory
    for year in (2008, 2009, 2010):
        assert at(result, t=year, r="A") == pytest.approx(at(ref, t=year, r="A"))
    assert at(result, t=2005, r="A") == pytest.approx(10.0)  # history untouched

    with pytest.raises(ValueError, match="not found"):
        extrapolate(h_param(), scn, parameters={})


def manager_scn(name, value, ext_type="target"):
    definition = ExtrapolationDefinition(name=name, dim_letters=("r",))
    return make_scn(definition, dimset(R), rows=[(value, {}, {"year": 2008, "type": ext_type})])


def test_manager_dependency_order():
    manager = ParameterExtrapolationManager(historical_time=H, extended_time=T)
    parameters = {"p_a": h_param("p_a"), "p_b": h_param("p_b"), "p_c": h_param("p_c")}
    # p_a references p_b although p_b is defined later; p_b must be extrapolated first
    # (extrapolating p_a against the raw h-dim p_b would raise)
    scenario_parameters = {"p_a": manager_scn("p_a", "p_b"), "p_b": manager_scn("p_b", 4.0)}
    result = manager.apply_prm_extrapolation(parameters, scenario_parameters)

    assert at(result["p_b"], t=2010, r="A") == pytest.approx(4.0)
    assert at(result["p_a"], t=2010, r="A") == pytest.approx(4.0)  # follows extrapolated p_b
    assert result["p_c"] is parameters["p_c"]  # non-extrapolated parameters untouched


def test_manager_circular_reference_raises():
    manager = ParameterExtrapolationManager(historical_time=H, extended_time=T)
    parameters = {"p_a": h_param("p_a"), "p_b": h_param("p_b")}
    scenario_parameters = {"p_a": manager_scn("p_a", "p_b"), "p_b": manager_scn("p_b", "p_a")}
    with pytest.raises(ValueError, match="Circular reference"):
        manager.apply_prm_extrapolation(parameters, scenario_parameters)


def test_manager_create_new():
    manager = ParameterExtrapolationManager(historical_time=H, extended_time=T)

    # the stock_factor pattern: no input data, created with baseline 1 for type factor
    definition = ExtrapolationDefinition(name="new_factor", dim_letters=("r",), create_new=True)
    scn = make_scn(definition, dimset(R), rows=[(0.5, {}, {"year": 2008, "type": "factor"})])
    result = manager.apply_prm_extrapolation({}, {"new_factor": scn})
    assert at(result["new_factor"], t=2005, r="A") == pytest.approx(1.0)
    assert at(result["new_factor"], t=2006, r="A") == pytest.approx(1.0 - 0.5 / 3)
    assert at(result["new_factor"], t=2008, r="A") == pytest.approx(0.5)

    # without create_new, a missing parameter is an error
    definition = ExtrapolationDefinition(name="absent", dim_letters=("r",))
    scn = make_scn(definition, dimset(R), rows=[(0.5, {}, {"year": 2008, "type": "factor"})])
    with pytest.raises(ValueError, match="not found in parameters"):
        manager.apply_prm_extrapolation({}, {"absent": scn})


# --- F. split renormalization -------------------------------------------------------


def split_param() -> fd.Parameter:
    """Shares on (h, s) summing to 1: X=0.5, Y=0.3, Z=0.2."""
    values = np.tile(np.array([0.5, 0.3, 0.2]), (len(H.items), 1))
    return fd.Parameter(name="split", dims=dimset(H, S), values=values)


def split_scn(target, balancing_item=None) -> ExtrapolationScenarioParameter:
    definition = ExtrapolationDefinition(
        name="split",
        dim_letters=("s",),
        split_dimension_letter="s",
        split_balancing_item=balancing_item,
    )
    return make_scn(
        definition, dimset(S), rows=[(target, {"Structure": "X"}, {"year": 2008, "type": "target"})]
    )


def test_split_proportional():
    result = extrapolate(split_param(), split_scn(target=0.8))

    np.testing.assert_allclose(result.sum_over("s").values, 1.0)  # sums to 1 for all years
    np.testing.assert_allclose(result[{"t": H}].values, split_param().values)  # history exact
    assert at(result, t=2008, s="X") == pytest.approx(0.8)
    # untargeted items share the remainder proportionally (baseline ratio Y:Z = 3:2)
    assert at(result, t=2008, s="Y") == pytest.approx(0.12)
    assert at(result, t=2008, s="Z") == pytest.approx(0.08)


def test_split_balancing_item():
    result = extrapolate(split_param(), split_scn(target=0.6, balancing_item="Z"))

    np.testing.assert_allclose(result.sum_over("s").values, 1.0)
    np.testing.assert_allclose(result[{"s": "Y"}].values, 0.3)  # untargeted item keeps baseline
    assert at(result, t=2008, s="X") == pytest.approx(0.6)
    assert at(result, t=2008, s="Z") == pytest.approx(0.1)  # balancing item absorbs the shift


def test_split_infeasible_target_raises():
    # target 0.8 with Y fixed at 0.3 would push the balancing item to -0.1
    with pytest.raises(ValueError, match="negative shares"):
        extrapolate(split_param(), split_scn(target=0.8, balancing_item="Z"))


# --- G. combined target and factor layers (cement ratio example) --------------------

M = fd.Dimension(name="Material", letter="m", items=["concrete", "mortar"])
CEMENT_RATIO_BASELINE = np.array([[0.15, 0.25], [0.10, 0.20]])  # (r, m), differs by region
LAST_HISTORICAL_YEAR = H.items[-1]


def cement_ratio_param() -> fd.Parameter:
    """Historical cement ratio on (h, r, m), constant in time."""
    values = np.tile(CEMENT_RATIO_BASELINE, (len(H.items), 1, 1))
    return fd.Parameter(name="cement_ratio", dims=dimset(H, R, M), values=values)


def cement_ratio_target() -> fd.Parameter:
    """Static endpoint on (r, m): regional values half-way blended to their weighted global mean."""
    regional = fd.Parameter(dims=dimset(R, M), values=CEMENT_RATIO_BASELINE)
    weights = fd.Parameter(dims=dimset(R), values=np.array([1.0, 3.0]))
    global_share = fd.Parameter(dims=dimset(R), values=np.array([0.5, 0.5]))
    return blend_regional_with_global_mean(
        regional, weights, global_share, name="cement_ratio_target"
    )


def cement_ratio_scn(target_year=None, factor=None, factor_year=None, blending_function="linear"):
    """Cement ratio scenario with an optional target (referenced parameter) and factor layer."""
    definition = ExtrapolationDefinition(
        name="cement_ratio", dim_letters=("r", "m"), blending_function=blending_function
    )
    rows = []
    if target_year is not None:
        rows.append(("cement_ratio_target", {}, {"year": target_year, "type": "target"}))
    if factor is not None:
        rows.append((factor, {}, {"year": factor_year, "type": "factor"}))
    return make_scn(definition, dimset(R, M), rows)


def extrapolate_cement_ratio(scn) -> fd.Parameter:
    return extrapolate(
        cement_ratio_param(), scn, parameters={"cement_ratio_target": cement_ratio_target()}
    )


def blend_weight(end_year: int, blending_function: str) -> np.ndarray:
    """Blend weight w(t) on T, 0 up to the last historical year and 1 from end_year on."""
    years = np.array(T.items, dtype=float)
    position = (years - LAST_HISTORICAL_YEAR) / (end_year - LAST_HISTORICAL_YEAR)
    return blending_factor(position, blending_function)


def target_blend(target_year: int, blending_function: str) -> np.ndarray:
    """Closed-form target blend P(t) on (t, r, m): last historical value to the target."""
    weight = blend_weight(target_year, blending_function)[:, None, None]
    last_historical = CEMENT_RATIO_BASELINE[None, :, :]
    target = cement_ratio_target().values[None, :, :]
    return last_historical + (target - last_historical) * weight


@pytest.mark.parametrize("blending_function", ["linear", "poly_mix"])
def test_target_only_matches_closed_form(blending_function):
    result = extrapolate_cement_ratio(cement_ratio_scn(2010, blending_function=blending_function))

    assert result.dims.letters == ("t", "r", "m")
    np.testing.assert_allclose(result[{"t": H}].values, cement_ratio_param().values)
    np.testing.assert_allclose(result.values, target_blend(2010, blending_function))
    np.testing.assert_allclose(result[{"t": 2010}].values, cement_ratio_target().values)


def test_unit_factor_equals_target_only():
    target_only = extrapolate_cement_ratio(cement_ratio_scn(2010))
    with_unit_factor = extrapolate_cement_ratio(cement_ratio_scn(2010, 1.0, 2008))

    np.testing.assert_allclose(with_unit_factor.values, target_only.values)


@pytest.mark.parametrize("blending_function", ["linear", "poly_mix"])
@pytest.mark.parametrize("target_year, factor_year", [(2010, 2010), (2010, 2008), (2008, 2010)])
def test_factor_scales_target_blend(target_year, factor_year, blending_function):
    factor = 0.95
    scn = cement_ratio_scn(target_year, factor, factor_year, blending_function)
    assert scn.referenced_parameters() == ["cement_ratio_target"]
    result = extrapolate_cement_ratio(scn)

    # value(t) = P(t) * (1 + (f - 1) * w(t)), with w following the factor's own year
    target_values = target_blend(target_year, blending_function)
    factor_weight = blend_weight(factor_year, blending_function)[:, None, None]
    np.testing.assert_allclose(result.values, target_values * (1 + (factor - 1) * factor_weight))

    np.testing.assert_allclose(result[{"t": H}].values, cement_ratio_param().values)
    factor_year_index = T.items.index(factor_year)
    np.testing.assert_allclose(
        result[{"t": factor_year}].values, target_values[factor_year_index] * factor
    )
    np.testing.assert_allclose(
        result[{"t": 2010}].values, factor * cement_ratio_target().values
    )  # after both years


def test_untyped_rows_with_both_types_raise():
    definition = ExtrapolationDefinition(name="cement_ratio", dim_letters=("r", "m"))
    scn = make_scn(
        definition,
        dimset(R, M),
        rows=[
            ("cement_ratio_target", {}, {"year": 2010, "type": "target"}),
            (0.95, {}, {"year": 2008, "type": "factor"}),
            (0.9, {"Region": "A"}, {}),
        ],
    )
    with pytest.raises(ValueError, match="must declare its 'type'"):
        extrapolate_cement_ratio(scn)


def test_untyped_rows_follow_single_declared_type():
    definition = ExtrapolationDefinition(name="p", dim_letters=("r",))
    scn = make_scn(
        definition,
        dimset(R),
        rows=[
            (4.0, {}, {"year": 2008, "type": "target"}),
            (6.0, {"Region": "A"}, {}),  # overwrites the value, keeps year and type
        ],
    )
    result = extrapolate(h_param(), scn)
    assert at(result, t=2008, r="A") == pytest.approx(6.0)
    assert at(result, t=2008, r="B") == pytest.approx(4.0)


def test_split_with_target_and_factor_sums_to_one():
    definition = ExtrapolationDefinition(
        name="split", dim_letters=("s",), split_dimension_letter="s"
    )
    scn = make_scn(
        definition,
        dimset(S),
        rows=[
            (0.6, {"Structure": "X"}, {"year": 2008, "type": "target"}),
            (0.5, {"Structure": "Y"}, {"year": 2010, "type": "factor"}),
        ],
    )
    result = extrapolate(split_param(), scn)

    np.testing.assert_allclose(result.sum_over("s").values, 1.0)
    np.testing.assert_allclose(result[{"t": H}].values, split_param().values)
    assert at(result, t=2010, s="X") == pytest.approx(0.6)  # target kept
    assert at(result, t=2010, s="Y") == pytest.approx(0.15)  # factor kept
    assert at(result, t=2010, s="Z") == pytest.approx(0.25)  # only unspecified item absorbs


def test_manager_create_new_with_both_layers_raises():
    manager = ParameterExtrapolationManager(historical_time=H, extended_time=T)
    definition = ExtrapolationDefinition(name="new", dim_letters=("r",), create_new=True)
    rows = [
        (4.0, {}, {"year": 2008, "type": "target"}),
        (0.5, {}, {"year": 2008, "type": "factor"}),
    ]
    with pytest.raises(ValueError, match="both 'target' and 'factor'"):
        manager.apply_prm_extrapolation({}, {"new": make_scn(definition, dimset(R), rows)})


# --- H. CriticallyDampedBlender -----------------------------------------------------


def test_critically_damped_blender():
    time = np.arange(2000, 2101)
    historical = np.arange(6, dtype=float).reshape(-1, 1)  # ramp 0..5
    prediction = np.full((len(time), 1), 50.0)
    blended = PDController(time=time, historical=historical, prediction=prediction).blend(
        approaching_time=10
    )

    np.testing.assert_allclose(blended[:6], historical)  # history preserved exactly
    assert abs(blended[-1, 0] - 50.0) < 0.5  # converges to the prediction long-term


N_TREND_YEARS = 10


def test_critically_damped_blender_initial_slope_is_weighted_trend():
    time = np.arange(2000, 2101)
    # linear trend with slope 2 over the last N_TREND_YEARS, preceded by an outlier
    historical = 2.0 * np.arange(N_TREND_YEARS + 1, dtype=float).reshape(-1, 1)
    historical[0] = 100.0
    blender = PDController(
        time=time,
        historical=historical,
        prediction=np.zeros((len(time), 1)),
        initial_slope="weighted_regression",
        n_trend_years=N_TREND_YEARS,
    )
    np.testing.assert_allclose(blender._weighted_trend_slope(len(historical) - 1), [2.0])

    # recent years are weighted more: a jump in the last year pulls the slope up more
    # than the same jump in the first year of the window pulls it down
    jump_last = 2.0 * np.arange(N_TREND_YEARS, dtype=float).reshape(-1, 1)
    jump_last[-1] += 10.0
    jump_first = 2.0 * np.arange(N_TREND_YEARS, dtype=float).reshape(-1, 1)
    jump_first[0] += 10.0
    slope_last = PDController(
        time=time,
        historical=jump_last,
        prediction=np.zeros((len(time), 1)),
        initial_slope="weighted_regression",
        n_trend_years=N_TREND_YEARS,
    )._weighted_trend_slope(N_TREND_YEARS - 1)
    slope_first = PDController(
        time=time,
        historical=jump_first,
        prediction=np.zeros((len(time), 1)),
        initial_slope="weighted_regression",
        n_trend_years=N_TREND_YEARS,
    )._weighted_trend_slope(N_TREND_YEARS - 1)
    assert slope_last[0] - 2.0 > 2.0 - slope_first[0] > 0


def test_critically_damped_blend_flodym_array():
    dims = fd.DimensionSet(
        dim_list=[
            fd.Dimension(name="Region", letter="r", items=["A", "B"]),
            fd.Dimension(name="Time", letter="t", items=list(range(2000, 2101))),
        ]
    )
    values = np.full(dims.shape, 50.0)
    values[:, :6] = np.arange(6, dtype=float)
    array = fd.FlodymArray(dims=dims, values=values)
    n_trend_years = fd.FlodymArray(dims=dims[("r",)], values=np.array([10.0, 2.0]))
    blended = critically_damped_blend(
        array, n_historical=6, n_trend_years=n_trend_years, approaching_time=10
    )

    assert blended.dims.letters == ("r", "t")
    np.testing.assert_allclose(blended.values[:, :6], values[:, :6])
    np.testing.assert_allclose(blended.values[:, -1], 50.0, atol=0.5)


def test_weighted_trend_slope_element_dependent_window():
    time = np.arange(2000, 2101)
    # quadratic history: the slope of the regression depends on the window length
    historical = (np.arange(10, dtype=float) ** 2).reshape(-1, 1).repeat(2, axis=1)
    blender = PDController(
        time=time,
        historical=historical,
        prediction=np.zeros((len(time), 2)),
        initial_slope="weighted_regression",
        n_trend_years=np.array([10, 2]),
    )
    slopes = blender._weighted_trend_slope(9)
    # window of 2 years is the finite difference of the last two points
    np.testing.assert_allclose(slopes[1], 81.0 - 64.0)
    # each element equals the result for a scalar window of the same length
    scalar_blender = PDController(
        time=time,
        historical=historical[:, :1],
        prediction=np.zeros((len(time), 1)),
        initial_slope="weighted_regression",
        n_trend_years=10,
    )
    np.testing.assert_allclose(slopes[0], scalar_blender._weighted_trend_slope(9)[0])
    assert slopes[0] < slopes[1]
