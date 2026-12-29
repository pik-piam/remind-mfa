import logging

import flodym as fd
import pytest

from remind_mfa.common.common_definition import RemindMFAParameterDefinition
from remind_mfa.common.helpers import ModelNames
from remind_mfa.common.region_aggregation import RegionAggregations
from remind_mfa.common.scenarios import ScenarioReader

# (iso249, gtap155, eu21, h12) rows of the region mapping test files
# TODO: gtap155 currently has some regions that are the same as iso249, which stays the default
REGION_MAPPING = [
    ("DEU", "DEU", "DEU", "EUR"),
    ("FRA", "FRA", "FRA", "EUR"),
    ("ITA", "ITA", "ECS", "EUR"),
    ("NOR", "NOR", "NEN", "NEU"),
    ("CHN", "CHN", "CHA", "CHA"),
    ("USA", "USA", "USA", "USA"),
]
EU21_REGIONS = ["CHA", "DEU", "FRA", "NEN"]


@pytest.mark.parametrize(
    "value, expected",
    [
        (
            "{year: 2030, type: target}",
            {"year": 2030, "type": "target"},
        ),
        (
            "{Region: [IND, LAM, OAS, SSA], Stock Type: Res, Function: RS}",
            {"Region": ["IND", "LAM", "OAS", "SSA"], "Stock Type": "Res", "Function": "RS"},
        ),
        (
            "{Region: SSA, Function: [RS, RM, Com], Structure: M}",
            {"Region": "SSA", "Function": ["RS", "RM", "Com"], "Structure": "M"},
        ),
    ],
)
def test_parse_dict_column_uses_yaml(value, expected):
    assert ScenarioReader._parse_dict_column(value) == expected


def test_parse_dict_column_rejects_non_mappings():
    with pytest.raises(ValueError, match="Could not parse YAML dict column"):
        ScenarioReader._parse_dict_column("{[1, 2, 3]}")


@pytest.fixture
def mappings_path(tmp_path):
    path = tmp_path / "regional"
    path.mkdir()
    gtap = [f"Name;{iso};{gtap}" for iso, gtap, _, _ in REGION_MAPPING]
    eu21 = [f"Name;{iso};{eu21};rest" for iso, _, eu21, _ in REGION_MAPPING]
    h12 = [f"{i};Name;{iso};{h12}" for i, (iso, _, _, h12) in enumerate(REGION_MAPPING)]
    (path / "regionmappingGTAP12custom.csv").write_text(
        "\n".join(["X;CountryCode;RegionCode", *gtap]) + "\n", encoding="utf-8"
    )
    (path / "regionmapping_21_EU11.csv").write_text(
        "\n".join(["X;CountryCode;RegionCode;missingH12", *eu21]) + "\n", encoding="utf-8"
    )
    (path / "regionmappingH12.csv").write_text(
        "\n".join(["X;CountryCode;RegionCode", *h12]) + "\n", encoding="utf-8"
    )
    return path


@pytest.mark.parametrize(
    "regions, region, expected",
    [
        (EU21_REGIONS, "EUR", ["DEU", "FRA"]),
        (EU21_REGIONS, "NEU", ["NEN"]),
        (EU21_REGIONS, "USA", None),
        (EU21_REGIONS, "XYZ", None),
        (["DEU", "FRA", "ITA", "NOR"], "EUR", ["DEU", "FRA", "ITA"]),
        (["DEU", "FRA", "ITA", "NOR"], "ECS", ["ITA"]),
        (["EUR", "NEU", "CHA"], "DEU", None),
    ],
)
def test_region_aggregation_members(mappings_path, regions, region, expected):
    assert RegionAggregations(mappings_path, regions).members(region) == expected


def test_region_aggregation_reads_files_only_when_needed(tmp_path):
    aggregations = RegionAggregations(tmp_path / "missing", EU21_REGIONS)
    with pytest.raises(FileNotFoundError, match="piam_mappings"):
        aggregations.members("EUR")


def test_scenario_reader_resolves_aggregate_regions(mappings_path, tmp_path, caplog):
    scenarios_path = tmp_path / "scenarios"
    scenarios_path.mkdir()
    (scenarios_path / "inheritance.csv").write_text("scenario,parent,\nBASE,\n", encoding="utf-8")
    (scenarios_path / "BASE.csv").write_text(
        "parameter,models,value,extra,index,description\n"
        "share,all,1.0,,,\n"
        "share,all,2.0,,{Region: EUR},\n"
        'share,all,3.0,,"{Region: [CHA, XYZ]}",\n',
        encoding="utf-8",
    )
    dims = fd.DimensionSet(dim_list=[fd.Dimension(name="Region", letter="r", items=EU21_REGIONS)])
    reader = ScenarioReader(
        name="BASE",
        base_path=str(scenarios_path),
        model=ModelNames.STEEL,
        dims=dims,
        parameter_definitions=[RemindMFAParameterDefinition(name="share", dim_letters=("r",))],
        region_mappings_path=str(mappings_path),
    )
    with caplog.at_level(logging.INFO):
        parameters = reader.get_parameters()
    assert parameters["share"].values.tolist() == [3.0, 2.0, 2.0, 1.0]
    assert "aggregate region 'EUR'" in caplog.text
    assert any(r.levelno == logging.WARNING and "'XYZ'" in r.message for r in caplog.records)


def test_scenario_reader_skips_inactive_parameters(tmp_path):
    scenarios_path = tmp_path / "scenarios"
    scenarios_path.mkdir()
    (scenarios_path / "inheritance.csv").write_text("scenario,parent,\nBASE,\n", encoding="utf-8")
    (scenarios_path / "BASE.csv").write_text(
        "parameter,models,value,extra,index,description\n"
        "share,all,1.0,,,\n"
        "module_share,all,2.0,,{Structure: Timber},\n",
        encoding="utf-8",
    )
    dims = fd.DimensionSet(dim_list=[fd.Dimension(name="Region", letter="r", items=EU21_REGIONS)])

    def make_reader(inactive_parameters: set[str]) -> ScenarioReader:
        return ScenarioReader(
            name="BASE",
            base_path=str(scenarios_path),
            model=ModelNames.CEMENT,
            dims=dims,
            parameter_definitions=[RemindMFAParameterDefinition(name="share", dim_letters=("r",))],
            inactive_parameters=inactive_parameters,
        )

    parameters = make_reader({"module_share"}).get_parameters()
    assert parameters["share"].values.tolist() == [1.0] * len(EU21_REGIONS)
    assert "module_share" not in parameters

    with pytest.raises(ValueError, match="undefined scenario parameter 'module_share'"):
        make_reader(set()).get_parameters()


@pytest.fixture
def child_scenarios_path(tmp_path):
    """Scenarios BASE and CHILD (inheriting from BASE), setting `share` and `factor`."""
    scenarios_path = tmp_path / "scenarios"
    scenarios_path.mkdir()
    (scenarios_path / "inheritance.csv").write_text(
        "scenario,parent,\nBASE,\nCHILD,BASE\n", encoding="utf-8"
    )
    (scenarios_path / "BASE.csv").write_text(
        "parameter,models,value,extra,index,description\nshare,all,1.0,,,\nfactor,all,1.0,,,\n",
        encoding="utf-8",
    )
    (scenarios_path / "CHILD.csv").write_text(
        "parameter,models,value,extra,index,description\nshare,all,2.0,,,\n", encoding="utf-8"
    )
    return scenarios_path


def make_child_reader(
    scenarios_path, parameter_switches: dict[str, bool], name: str = "CHILD"
) -> ScenarioReader:
    dims = fd.DimensionSet(dim_list=[fd.Dimension(name="Region", letter="r", items=EU21_REGIONS)])
    return ScenarioReader(
        name=name,
        base_path=str(scenarios_path),
        model=ModelNames.CEMENT,
        dims=dims,
        parameter_definitions=[
            RemindMFAParameterDefinition(name="share", dim_letters=("r",)),
            RemindMFAParameterDefinition(name="factor", dim_letters=("r",)),
        ],
        parameter_switches=parameter_switches,
    )


@pytest.mark.parametrize(
    "parameter_switches, expected_share",
    [({}, 2.0), ({"share": True}, 2.0), ({"share": False}, 1.0)],
)
def test_scenario_reader_switches_off_parameters_of_selected_scenario(
    child_scenarios_path, parameter_switches, expected_share
):
    parameters = make_child_reader(child_scenarios_path, parameter_switches).get_parameters()
    assert parameters["share"].values.tolist() == [expected_share] * len(EU21_REGIONS)
    assert parameters["factor"].values.tolist() == [1.0] * len(EU21_REGIONS)


def test_scenario_reader_applies_parent_scenarios_of_switched_off_parameters(
    child_scenarios_path,
):
    # `factor` is only set by the parent scenario, which is applied in full
    parameters = make_child_reader(child_scenarios_path, {"factor": False}).get_parameters()
    assert parameters["factor"].values.tolist() == [1.0] * len(EU21_REGIONS)


@pytest.mark.parametrize("is_on", [True, False])
def test_scenario_reader_rejects_unknown_parameter_switches(child_scenarios_path, is_on):
    reader = make_child_reader(child_scenarios_path, {"shares": is_on})
    with pytest.raises(ValueError, match=r"Unknown scenario parameters \['shares'\]"):
        reader.get_parameters()


def test_scenario_reader_switches_off_parameters_of_scenario_without_parent(
    child_scenarios_path,
):
    # BASE has no parent scenario, so no scenario sets `share`
    reader = make_child_reader(child_scenarios_path, {"share": False}, name="BASE")
    assert reader.get_parameters()["share"].values.tolist() == [0.0] * len(EU21_REGIONS)
