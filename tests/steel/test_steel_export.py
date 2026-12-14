"""Tests of the steel variables exported to mrindustry."""

import flodym as fd
import numpy as np
import pytest

from remind_mfa.steel.steel_export import SteelDataExporter
from remind_mfa.steel.steel_mfa_system_future import SteelMFASystem
from remind_mfa.steel.steel_mfa_system_historical import SteelMFASystemHistorical

T = fd.Dimension(name="Time", letter="t", items=[2022, 2023, 2024])
H = fd.Dimension(name="Historical Time", letter="h", items=[2022])
R = fd.Dimension(name="Region", letter="r", items=["A", "B"])
DIMS = fd.DimensionSet(dim_list=[T, H, R])

ORE_BASED_PRODUCTION = np.array([[50.0, 1.0], [60.0, 0.0], [70.0, 10.0]])
SCRAP_BASED_PRODUCTION = np.array([[10.0, 2.0], [20.0, 5.0], [30.0, 0.0]])
HISTORICAL_YEARS = slice(0, len(H.items))
ROUTE_VARIABLES = ["steel_production_bof", "steel_production_eaf_scrap", "steel_production_eaf_dri"]
TOTAL_VARIABLE = "steel_production_total"


def make_system[SystemT: fd.MFASystem](
    system_cls: type[SystemT], time_letter: str, ore_based: np.ndarray, scrap_based: np.ndarray
) -> SystemT:
    """Steel system with only the flows from the two production routes to forming."""
    processes = fd.make_processes(
        ["sysenv", "steel_production_ore_based", "steel_production_scrap_based", "forming"]
    )
    dims = DIMS[time_letter, "r"]
    flows = {}
    for route, values in (
        ("steel_production_ore_based", ore_based),
        ("steel_production_scrap_based", scrap_based),
    ):
        name = f"{route} => forming"
        flows[name] = fd.Flow(
            from_process=processes[route], to_process=processes["forming"], dims=dims, name=name
        )
        flows[name].values[...] = values
    return system_cls.model_construct(
        dims=dims, parameters={}, processes=processes, flows=flows, stocks={}
    )


@pytest.fixture
def mrindustry_arrays() -> dict[str, fd.FlodymArray]:
    """Total and route production of steel systems with the production flows above."""
    future_mfa = make_system(SteelMFASystem, "t", ORE_BASED_PRODUCTION, SCRAP_BASED_PRODUCTION)
    historical_mfa = make_system(
        SteelMFASystemHistorical,
        "h",
        ORE_BASED_PRODUCTION[HISTORICAL_YEARS],
        SCRAP_BASED_PRODUCTION[HISTORICAL_YEARS],
    )
    return {
        variable.name: variable.calculation_function(
            historical_mfa if variable.historical else future_mfa
        )
        for variable in SteelDataExporter.model_construct().get_mrindustry_variables()
        if variable.name in (TOTAL_VARIABLE, *ROUTE_VARIABLES)
    }


def test_routes_sum_to_total_production(mrindustry_arrays: dict[str, fd.FlodymArray]):
    routes = sum(mrindustry_arrays[name].values for name in ROUTE_VARIABLES)
    total = mrindustry_arrays[TOTAL_VARIABLE].values[HISTORICAL_YEARS]
    np.testing.assert_allclose(routes, total)
