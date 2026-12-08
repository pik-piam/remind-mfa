"""Tests of reading and comparing the cs3r/cs4r files of madrat outputs."""

import tarfile
from pathlib import Path

import pandas as pd
import pytest

from remind_mfa.common.madrat_files import (
    MadratFiles,
    compare_madrat_files,
    parse_magpie_text,
    region_mapping,
)

FEDEMAND = """* description: demand pathways
* creation date: {date}
2020,OAS,SSP1,ue_cement,1.5
2020,OAS,SSP1,ue_steel_primary,{steel}
2030,ENC,SSP2,ue_cement,NA
"""
POPULATION = """* unit: million
dummy,dummy,SSP1,SSP2
1990,OAS,10.5,11
1995,ENC,2,3
"""
COEFFICIENTS = """* description: coefficients without year or region
ngcc,tower,1.558
ngcc,once,0.559
"""
MFA_PARAMETER = """* note: dimensions: (Historical Time,Region,Production Process,value)
1900,LAM,BOF,13.5
1900,OAS,EAF,2
"""
REGION_MAPPING = """X;CountryCode;RegionCode
Afghanistan;AFG;OAS
Germany;DEU;ENC
"""


def test_cs4r_files_have_year_region_and_numbered_data_dimensions():
    data = parse_magpie_text(FEDEMAND.format(date="today", steel=2), "f_fedemandInd.cs4r")
    assert list(data.columns) == ["year", "region", "dim1", "dim2", "value"]
    assert data["year"].tolist() == [2020, 2020, 2030]
    assert data["value"].iloc[:2].tolist() == [1.5, 2.0]
    assert pd.isna(data["value"].iloc[2])


def test_cs3r_files_are_melted_into_one_row_per_value():
    data = parse_magpie_text(POPULATION, "f_pop.cs3r")
    assert list(data.columns) == ["year", "region", "dim1", "value"]
    assert sorted(zip(data["region"], data["dim1"], data["value"])) == [
        ("ENC", "SSP1", 2.0),
        ("ENC", "SSP2", 3.0),
        ("OAS", "SSP1", 10.5),
        ("OAS", "SSP2", 11.0),
    ]


def test_files_without_year_and_region_only_have_data_dimensions():
    data = parse_magpie_text(COEFFICIENTS, "WaterConsCoef.cs4r")
    assert list(data.columns) == ["dim1", "dim2", "value"]


def test_data_dimensions_are_named_after_the_dimensions_note():
    data = parse_magpie_text(MFA_PARAMETER, "st_steel_production_by_process.cs4r")
    assert list(data.columns) == ["year", "region", "Production Process", "value"]


def write_output(folder: Path, files: dict[str, str]) -> Path:
    folder.mkdir()
    for name, content in files.items():
        (folder / name).write_text(content)
    return folder


def as_archive(folder: Path) -> Path:
    archive = folder.with_suffix(".tgz")
    with tarfile.open(archive, "w:gz") as tar:
        for path in sorted(folder.iterdir()):
            tar.add(path, arcname=f"./{path.name}")
    return archive


@pytest.fixture
def old_folder(tmp_path: Path) -> Path:
    return write_output(
        tmp_path / "old",
        {
            "f_fedemandInd.cs4r": FEDEMAND.format(date="yesterday", steel=2),
            "f_pop.cs3r": POPULATION,
            "WaterConsCoef.cs4r": COEFFICIENTS,
            "regionmapping_21_EU11.csv": REGION_MAPPING,
        },
    )


@pytest.fixture
def new_folder(tmp_path: Path) -> Path:
    return write_output(
        tmp_path / "new",
        {
            "f_fedemandInd.cs4r": FEDEMAND.format(date="today", steel=2.5),
            "f_pop.cs3r": "* modified header\n" + POPULATION,
            "st_steel_production_by_process.cs4r": MFA_PARAMETER,
        },
    )


@pytest.mark.parametrize("archive", [False, True], ids=["folder", "archive"])
def test_folders_and_archives_list_and_read_the_same_files(old_folder: Path, archive: bool):
    files = MadratFiles(as_archive(old_folder) if archive else old_folder)
    assert files.names() == ["WaterConsCoef.cs4r", "f_fedemandInd.cs4r", "f_pop.cs3r"]
    assert "regionmapping_21_EU11.csv" in files
    assert len(files.read("f_pop.cs3r")) == 4
    assert region_mapping(files).to_dict() == {"AFG": "OAS", "DEU": "ENC"}
    with pytest.raises(KeyError, match="missing.cs4r"):
        files.read("missing.cs4r")


def test_comparison_reports_the_status_and_differences_of_each_file(
    old_folder: Path, new_folder: Path
):
    summary = compare_madrat_files(
        MadratFiles(as_archive(old_folder)), MadratFiles(new_folder)
    ).set_index("file")
    assert summary["status"].to_dict() == {
        "WaterConsCoef.cs4r": "only in old",
        "f_fedemandInd.cs4r": "differs",
        "f_pop.cs3r": "identical",
        "st_steel_production_by_process.cs4r": "only in new",
    }
    assert summary.loc["f_fedemandInd.cs4r", "max_abs_diff"] == pytest.approx(0.5)
    assert summary.loc["f_fedemandInd.cs4r", "max_rel_diff"] == pytest.approx(0.25)


def test_comparison_ignores_differences_within_the_tolerance(old_folder: Path, tmp_path: Path):
    new_folder = write_output(
        tmp_path / "close", {"f_fedemandInd.cs4r": FEDEMAND.format(date="now", steel=2.0000001)}
    )
    summary = compare_madrat_files(MadratFiles(old_folder), MadratFiles(new_folder), rtol=1e-6)
    assert summary.set_index("file").loc["f_fedemandInd.cs4r", "status"] == (
        "equal within tolerance"
    )
