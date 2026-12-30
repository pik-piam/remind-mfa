from pathlib import Path

import flodym as fd
import numpy as np
import pytest

from remind_mfa.cement.cement_mappings import CementEndUseSectors
from remind_mfa.common.common_mappings import EndUseSectors
from remind_mfa.plastics.plastics_mappings import PlasticsEndUseSectors
from remind_mfa.steel.steel_mappings import SteelEndUseSectors

DIMENSIONS_DIR = Path(__file__).parents[2] / "data_in" / "dimensions"


def read_end_use_items(model: str) -> list[str]:
    lines = (DIMENSIONS_DIR / model / "end_use.csv").read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip()]


@pytest.mark.parametrize(
    "model, sectors_cls",
    [
        ("steel", SteelEndUseSectors),
        ("cement", CementEndUseSectors),
        ("plastics", PlasticsEndUseSectors),
    ],
)
def test_mappings_cover_end_use_dimension_files(model: str, sectors_cls: type[EndUseSectors]):
    end_uses = read_end_use_items(model)
    sectors_cls().check_coverage(end_uses)
    assert set(sectors_cls.end_use_to_sector) == set(end_uses)


def make_steel_array() -> fd.FlodymArray:
    region = fd.Dimension(name="Region", letter="r", items=["EUR", "CHA"])
    end_use = fd.Dimension(name="End Use", letter="u", items=read_end_use_items("steel"))
    array = fd.FlodymArray(dims=fd.DimensionSet(dim_list=[region, end_use]))
    array.values = np.arange(1.0, 13.0).reshape(2, 6)
    return array


def test_aggregation_sums_end_uses_into_sectors_and_conserves_totals():
    array = make_steel_array()
    aggregated = SteelEndUseSectors().aggregate(array)

    assert aggregated.dims.letters == ("r", "Q")
    assert list(aggregated.dims["Q"].items) == list(EndUseSectors.sectors)
    np.testing.assert_allclose(aggregated.sum_over("Q").values, array.sum_over("u").values)
    # EUR: Buildings 1 + Infrastructure 2; Automotive 5 + Other Transport 6
    eur = aggregated[{"r": "EUR"}]
    assert eur[{"Q": "Construction"}].values.item() == 3.0
    assert eur[{"Q": "Transport"}].values.item() == 11.0
    assert eur[{"Q": "Machinery"}].values.item() == 3.0


def test_unmapped_end_use_raises():
    end_use = fd.Dimension(name="End Use", letter="u", items=["Buildings", "Spaceships"])
    array = fd.FlodymArray(dims=fd.DimensionSet(dim_list=[end_use]))
    with pytest.raises(ValueError, match="Spaceships"):
        SteelEndUseSectors().aggregate(array)
    with pytest.raises(KeyError, match="Spaceships"):
        SteelEndUseSectors().sector_of("Spaceships")
