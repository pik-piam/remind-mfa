"""Tests of the steel variables exported to mrindustry."""

import flodym as fd
import numpy as np
import pytest

from remind_mfa.common.common_export import CommonDataExporter
from remind_mfa.steel.steel_export import SteelDataExporter
from remind_mfa.steel.steel_mfa_system_future import SteelMFASystem

T = fd.Dimension(name="Time", letter="t", items=[2023, 2024])
R = fd.Dimension(name="Region", letter="r", items=["A", "B"])
DIMS = fd.DimensionSet(dim_list=[T, R])

ORE_BASED_PRODUCTION = np.array([[60.0, 0.0], [70.0, 10.0]])
SCRAP_BASED_PRODUCTION = np.array([[20.0, 5.0], [30.0, 0.0]])
ROUTE_VARIABLES = ["steel_production_bof", "steel_production_eaf_scrap", "steel_production_eaf_dri"]


@pytest.fixture
def mrindustry_arrays() -> dict[str, fd.FlodymArray]:
    """mrindustry route variables of a future steel system with the given production flows."""
    processes = fd.make_processes(
        ["sysenv", "steel_production_ore_based", "steel_production_scrap_based", "forming"]
    )
    flows = {}
    for route, values in (
        ("steel_production_ore_based", ORE_BASED_PRODUCTION),
        ("steel_production_scrap_based", SCRAP_BASED_PRODUCTION),
    ):
        name = f"{route} => forming"
        flows[name] = fd.Flow(
            from_process=processes[route], to_process=processes["forming"], dims=DIMS, name=name
        )
        flows[name].values[...] = values
    mfa = SteelMFASystem.model_construct(
        dims=DIMS, parameters={}, processes=processes, flows=flows, stocks={}
    )
    variables = SteelDataExporter.model_construct().get_mrindustry_variables()
    return {
        variable.name: variable.calculation_function(mfa)
        for variable in variables
        if variable.name in ROUTE_VARIABLES
    }


def test_route_variables_are_exported_in_tonnes_per_year():
    variables = SteelDataExporter.model_construct().get_mrindustry_variables()
    units = {variable.name: variable.unit for variable in variables}
    assert {name: units.get(name) for name in ROUTE_VARIABLES} == dict.fromkeys(
        ROUTE_VARIABLES, "t/yr"
    )


def test_routes_map_the_production_routes_to_furnaces(
    mrindustry_arrays: dict[str, fd.FlodymArray],
):
    np.testing.assert_allclose(
        mrindustry_arrays["steel_production_bof"].values, ORE_BASED_PRODUCTION
    )
    np.testing.assert_allclose(
        mrindustry_arrays["steel_production_eaf_scrap"].values, SCRAP_BASED_PRODUCTION
    )
    np.testing.assert_allclose(mrindustry_arrays["steel_production_eaf_dri"].values, 0.0)


def test_routes_sum_to_crude_steel_production_before_forming(
    mrindustry_arrays: dict[str, fd.FlodymArray],
):
    for name, array in mrindustry_arrays.items():
        assert array.dims.letters == ("t", "r")
        CommonDataExporter._check_mrindustry_values(name, array)
    total = sum(array.values for array in mrindustry_arrays.values())
    np.testing.assert_allclose(total, ORE_BASED_PRODUCTION + SCRAP_BASED_PRODUCTION)

