"""Tests that the cement scenario files combine convergence targets with scenario factors."""

import csv
from pathlib import Path

import flodym as fd
import numpy as np
import pytest

from remind_mfa.cement.cement_bottom_up_definition import bottom_up_scenario_parameters
from remind_mfa.cement.cement_definition import scenario_parameters as cement_scenario_parameters
from remind_mfa.common.common_definition import scenario_parameters as common_scenario_parameters
from remind_mfa.common.helpers import ModelNames
from remind_mfa.common.scenarios import ExtrapolationScenarioParameter, ScenarioReader

REPO_ROOT = Path(__file__).parents[2]
SCENARIOS_PATH = REPO_ROOT / "config" / "scenarios"
DIMENSIONS_PATH = REPO_ROOT / "data_in" / "dimensions" / "cement"

# letters and names of the scenario dimensions of the cement model (besides the regions)
DIMENSION_NAMES = {
    "u": "End Use",
    "m": "Construction Material",
    "c": "Common End Use",
    "b": "Bottom-up End Use",
    "d": "Residential Type",
    "s": "Structure",
}


def scenario_dims() -> fd.DimensionSet:
    dim_list = [fd.Dimension(name="Region", letter="r", items=["CHA", "IND", "USA"])]
    for letter, name in DIMENSION_NAMES.items():
        file_name = name.lower().replace(" ", "_").replace("-", "_")
        lines = (DIMENSIONS_PATH / f"{file_name}.csv").read_text(encoding="utf-8").splitlines()
        items = [line.strip() for line in lines if line.strip()]
        dim_list.append(fd.Dimension(name=name, letter=letter, items=items))
    return fd.DimensionSet(dim_list=dim_list)


def read_cement_scenario(name: str) -> dict:
    reader = ScenarioReader(
        name=name,
        base_path=str(SCENARIOS_PATH),
        model=ModelNames.CEMENT,
        dims=scenario_dims(),
        parameter_definitions=[
            *common_scenario_parameters,
            *cement_scenario_parameters,
            *bottom_up_scenario_parameters,
        ],
    )
    return reader.get_parameters()


def scenario_names() -> list[str]:
    with (SCENARIOS_PATH / "inheritance.csv").open(encoding="utf-8") as file:
        return [row["scenario"] for row in csv.DictReader(file) if row["scenario"]]


@pytest.mark.parametrize("scenario", scenario_names())
def test_scenario_layers_resolve_unambiguously(scenario):
    for parameter in read_cement_scenario(scenario).values():
        if isinstance(parameter, ExtrapolationScenarioParameter):
            assert None not in parameter.resolve_layers(), parameter.definition.name


@pytest.mark.parametrize(
    "scenario, name, factor",
    [
        ("BASE", "cement_ratio", 1.0),
        ("SSP1", "cement_ratio", 0.95),
        ("SSP1_CE", "cement_ratio", 0.85),
        ("BASE", "concrete_building_mi", 1.0),
        ("SSP1", "concrete_building_mi", 0.9),
        ("SSP1_CE", "concrete_building_mi", 0.8),
    ],
)
def test_scenario_factor_applies_on_top_of_convergence_target(scenario, name, factor):
    layers = read_cement_scenario(scenario)[name].resolve_layers()

    assert set(layers["target"].value.values.flat) == {f"{name}_target"}
    np.testing.assert_allclose(layers["factor"].value.values.astype(float), factor)


def test_absolute_scenario_target_overrides_convergence_target():
    layers = read_cement_scenario("SSP1")["unoccupied_floorspace_share"].resolve_layers()

    assert set(layers) == {"target"}
    np.testing.assert_allclose(layers["target"].value.values.astype(float), 0.05)
