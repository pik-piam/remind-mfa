"""Tests for the mrindustry export: its naming, its metadata and the clean-up of its values."""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import flodym as fd
import numpy as np
import pytest
from pydantic import ValidationError

from remind_mfa.common import helpers
from remind_mfa.common.code_version import CodeVersion
from remind_mfa.common.common_export import CommonDataExporter, RemindInputVariable
from remind_mfa.common.common_mappings import CommonDisplayNames
from remind_mfa.common.common_model import CommonModel
from remind_mfa.common.config_loader import load_config
from remind_mfa.common.helpers import ExportPrefixTemplate, ModelNames, get_model_class

SHA = "0123456789abcdef0123456789abcdef01234567"
VERSION = CodeVersion(remind_mfa_version="1.0.1", git_sha=SHA)
PREFIX = "mrindustry_1.0.1_01234567"
BATCH_FOLDER = f"{PREFIX}_batch"
DIMS = fd.DimensionSet(
    dim_list=[
        fd.Dimension(name="Time", letter="t", items=[2020, 2021]),
        fd.Dimension(name="Region", letter="r", items=["EUR", "USA"]),
    ]
)


class Exporter(CommonDataExporter):
    """Exporter of a single REMIND input variable."""

    def get_mrindustry_variables(self) -> list[RemindInputVariable]:
        array = fd.FlodymArray(dims=DIMS, values=np.array([[1.0, 2.0], [3.0, 4.0]]))
        return [RemindInputVariable(name="flow", calculation_function=lambda _: array, unit="t/yr")]


@pytest.fixture(autouse=True)
def fixed_code_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the exports independent of the state of this checkout and of earlier tests."""
    monkeypatch.setattr(CodeVersion, "detect", lambda: VERSION)
    monkeypatch.setattr(helpers, "_BATCH_EXPORT_PATH", None)


def mrindustry_config(model: ModelNames = ModelNames.STEEL) -> dict:
    """Configuration of a run with the mrindustry configuration layer."""
    return load_config(["default", "mrindustry"], model)


def make_run(
    export_path: Path, model: ModelNames = ModelNames.STEEL, scenario: str = "SSP2"
) -> tuple[Exporter, CommonModel]:
    """Exporter and computed model stand-in of a run with the mrindustry configuration.

    Args:
        export_path: Base folder of the export.
        model: Model of the run.
        scenario: Scenario of the run.
    """
    config = mrindustry_config(model)
    config["model_switches"]["scenario"] = scenario
    config["export"] |= {
        "path": str(export_path),
        "pickle": {"do_export": False},
        "csv": {"do_export": False},
    }
    cfg = get_model_class(model).ConfigCls(**config)
    exporter = Exporter(cfg=cfg.export, display_names=CommonDisplayNames())
    run = SimpleNamespace(cfg=cfg, name=model.value, future_mfa=None)
    return exporter, cast(CommonModel, run)


def run_folder(model: ModelNames, scenario: str, region_mapping: str) -> str:
    """Name of the run folder of a run with the mrindustry configuration.

    Args:
        model: Model of the run.
        scenario: Scenario of the run.
        region_mapping: Region mapping of the run.
    """
    transience = get_model_class(model).ConfigCls(**mrindustry_config(model)).transience
    name = (
        f"{PREFIX}_{model.value}_{scenario}_{region_mapping}_"
        f"{transience.transience_scenario}_{transience.trade_scenario}"
    )
    if transience.open_gem_alignment:
        name += "_OPEN-GEM"
    return name


def metadata_path(exporter: Exporter) -> Path:
    """Metadata file in the batch folder of a run."""
    return Path(exporter.run_path()).parent / "metadata.json"


def test_export_is_named_by_version_and_commit(tmp_path: Path):
    exporter, run = make_run(tmp_path)

    exporter.export(run)

    steel_run_folder = run_folder(ModelNames.STEEL, "SSP2", "iso249")
    files = (path for path in tmp_path.rglob("*") if path.is_file())
    assert sorted(path.relative_to(tmp_path).as_posix() for path in files) == [
        f"{BATCH_FOLDER}/metadata.json",
        f"{BATCH_FOLDER}/{steel_run_folder}/flow.csv",
    ]
    csv_path = tmp_path / BATCH_FOLDER / steel_run_folder / "flow.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "Time,Region,flow",
        "2020,EUR,1.0",
        "2020,USA,2.0",
        "2021,EUR,3.0",
        "2021,USA,4.0",
    ]


def test_metadata_describes_code_and_input_data(tmp_path: Path):
    exporter, run = make_run(tmp_path, model=ModelNames.CEMENT, scenario="SSP1")

    exporter.export(run)

    metadata = json.loads(metadata_path(exporter).read_text(encoding="utf-8"))
    assert metadata.pop("created").endswith("+00:00")
    assert metadata == {
        "remind_mfa_version": "1.0.1",
        "git_sha": SHA,
        "git_dirty": False,
        "input_data_revision": run.cfg.input.input_data_revision,
    }


def test_models_and_scenarios_share_the_batch_folder(tmp_path: Path):
    runs = [
        make_run(tmp_path, model=ModelNames.STEEL, scenario="SSP2"),
        make_run(tmp_path, model=ModelNames.CEMENT, scenario="SSP2"),
        make_run(tmp_path, model=ModelNames.PLASTICS, scenario="SSP1"),
    ]

    for exporter, run in runs:
        exporter.export(run)

    (batch_folder,) = tmp_path.iterdir()
    assert batch_folder.name == BATCH_FOLDER
    assert sorted(path.name for path in batch_folder.iterdir()) == [
        "metadata.json",
        run_folder(ModelNames.CEMENT, "SSP2", "iso249"),
        run_folder(ModelNames.PLASTICS, "SSP1", "eu21"),
        run_folder(ModelNames.STEEL, "SSP2", "iso249"),
    ]


def test_uncommitted_changes_are_written_as_patch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    patch = "diff --git a/model.py b/model.py\n"
    dirty = CodeVersion(remind_mfa_version="1.0.1", git_sha=SHA, git_patch=patch)
    monkeypatch.setattr(CodeVersion, "detect", lambda: dirty)
    exporter, run = make_run(tmp_path)

    exporter.export(run)

    patch_path = metadata_path(exporter).parent / "uncommitted_changes.patch"
    assert json.loads(metadata_path(exporter).read_text(encoding="utf-8"))["git_dirty"] is True
    assert patch_path.read_bytes() == patch.encode("utf-8")


def test_export_without_bundle_writes_metadata_into_the_run_folder(tmp_path: Path):
    exporter, run = make_run(tmp_path)
    exporter.cfg.bundle_export = False

    exporter.export(run)

    metadata_file = f"{run_folder(ModelNames.STEEL, 'SSP2', 'iso249')}/metadata.json"
    files = [path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("metadata.json")]
    assert files == [metadata_file]


def test_prefix_placeholders_are_filled():
    prefix = ExportPrefixTemplate("${date}_${version}_${hash}").fill()

    assert re.fullmatch(r"\d{4}-\d\d-\d\d--\d\d-\d\d-\d\d_1\.0\.1_01234567", prefix)


def test_prefix_with_unknown_placeholder_is_rejected():
    config = mrindustry_config()
    config["export"]["prefix"] = "mrindustry_${sha}"

    with pytest.raises(ValidationError, match="placeholders"):
        get_model_class(ModelNames.STEEL).ConfigCls(**config)


def test_negative_round_off_is_set_to_zero():
    array = fd.FlodymArray(dims=DIMS, values=np.array([[1e9, -1e-8], [5.0, 0.0]]))

    cleaned = CommonDataExporter._zero_round_off(array)

    np.testing.assert_array_equal(cleaned.values, [[1e9, 0.0], [5.0, 0.0]])
    CommonDataExporter._check_variable_values("mrindustry", "steel_production", cleaned)


def test_negative_values_beyond_round_off_are_reported():
    array = fd.FlodymArray(dims=DIMS, values=np.array([[1e9, -1.0], [5.0, 0.0]]))

    cleaned = CommonDataExporter._zero_round_off(array)

    with pytest.raises(ValueError, match="1 negative values"):
        CommonDataExporter._check_variable_values("mrindustry", "steel_production", cleaned)


def test_round_off_leaves_the_input_unchanged():
    values = np.array([[1e9, -1e-8], [5.0, 0.0]])
    array = fd.FlodymArray(dims=DIMS, values=values.copy())

    CommonDataExporter._zero_round_off(array)

    np.testing.assert_array_equal(array.values, values)
