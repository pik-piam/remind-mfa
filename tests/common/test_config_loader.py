import shutil
from pathlib import Path

import pytest

from remind_mfa.common.config_loader import CONFIG_DIR, ConfigStack, load_config
from remind_mfa.common.helpers import ModelNames


def copy_default_config(destination: Path) -> None:
    shutil.copy(CONFIG_DIR / "default.toml", destination / "default.toml")
    (destination / "scenarios").mkdir()


@pytest.mark.parametrize("model", list(ModelNames))
def test_default_config_validates_for_every_model(model):
    config = load_config(["default"], model)

    assert config["model"] == model.value
    assert config["export"]["path"] == str(Path.cwd() / "data_out")


def test_paths_are_relative_to_root_dir(tmp_path: Path):
    (tmp_path / "data_in").mkdir()
    (tmp_path / "config" / "scenarios").mkdir(parents=True)
    config_path = tmp_path / "custom.toml"
    config_path.write_text(
        '[base.input]\nmadrat_output_path = "madrat_overwrite"\n', encoding="utf-8"
    )

    config = load_config(
        [CONFIG_DIR / "default.toml", config_path], ModelNames.STEEL, root_dir=tmp_path
    )

    assert config["input"]["input_data_path"] == str(tmp_path / "data_in")
    assert config["input"]["scenarios_path"] == str(tmp_path / "config" / "scenarios")
    assert config["input"]["madrat_output_path"] == str(tmp_path / "madrat_overwrite")
    assert config["export"]["path"] == str(tmp_path / "data_out")


def test_absolute_scenarios_path_is_unchanged(tmp_path: Path):
    scenarios_path = tmp_path / "scenarios"
    config_path = tmp_path / "custom.toml"
    config_path.write_text(
        f'[base.input]\nscenarios_path = "{scenarios_path.as_posix()}"\n', encoding="utf-8"
    )
    scenarios_path.mkdir()

    config = load_config([CONFIG_DIR / "default.toml", config_path], ModelNames.STEEL)

    assert config["input"]["scenarios_path"] == str(scenarios_path)


def test_missing_input_path_is_rejected(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="input.input_data_path"):
        load_config([CONFIG_DIR / "default.toml"], ModelNames.STEEL, root_dir=tmp_path)


def test_model_overrides_all_base_layers(tmp_path):
    copy_default_config(tmp_path)
    (tmp_path / "first.toml").write_text(
        '[steel.model_switches]\nscenarios = ["model-first"]\n', encoding="utf-8"
    )
    (tmp_path / "second.toml").write_text(
        '[base.model_switches]\nscenarios = ["base-second"]\n', encoding="utf-8"
    )

    config = load_config(["default", "first", "second"], ModelNames.STEEL, config_dir=tmp_path)

    assert config["model_switches"]["scenarios"] == ["model-first"]


def test_later_layers_merge_mappings_and_replace_arrays(tmp_path):
    copy_default_config(tmp_path)
    (tmp_path / "first.toml").write_text(
        """
[steel.visualization]
sankey.plotter_args.exclude_processes = ["first", "shared"]
sankey.plotter_args.slice_dict.r = "EUR"
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "second.toml").write_text(
        """
[steel.visualization]
sankey.plotter_args.exclude_processes = ["second"]
sankey.plotter_args.slice_dict.t = 2040
""".strip(),
        encoding="utf-8",
    )

    config = load_config(["default", "first", "second"], ModelNames.STEEL, config_dir=tmp_path)
    plotter_args = config["visualization"]["sankey"]["plotter_args"]

    assert plotter_args["exclude_processes"] == ["second"]
    assert plotter_args["slice_dict"] == {"t": 2040, "r": "EUR"}


def test_missing_config_is_rejected(tmp_path):
    with pytest.raises(FileNotFoundError, match="not found"):
        load_config(["missing"], ModelNames.STEEL, config_dir=tmp_path)


def test_unknown_root_is_rejected(tmp_path):
    (tmp_path / "bad.toml").write_text("[aluminium]\nvalue = true\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Unknown top-level"):
        load_config(["bad"], ModelNames.STEEL, config_dir=tmp_path)


def test_root_values_must_be_tables(tmp_path):
    (tmp_path / "bad.toml").write_text('base = "not a table"\n', encoding="utf-8")

    with pytest.raises(ValueError, match="must be a table"):
        load_config(["bad"], ModelNames.STEEL, config_dir=tmp_path)


def test_unknown_nested_field_is_rejected(tmp_path):
    (tmp_path / "bad.toml").write_text(
        "[steel.model_switches]\nmisspelled = true\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="misspelled"):
        load_config(["bad"], ModelNames.STEEL, config_dir=tmp_path)


def test_overrides_take_precedence_over_model_sections(tmp_path):
    copy_default_config(tmp_path)
    (tmp_path / "model.toml").write_text(
        '[steel.model_switches]\nscenarios = ["model-value"]\n', encoding="utf-8"
    )

    config = ConfigStack.load(["default", "model"], tmp_path).resolve(
        ModelNames.STEEL, {"model_switches": {"scenarios": ["override"]}}
    )

    assert config["model_switches"]["scenarios"] == ["override"]


def test_later_overrides_take_precedence():
    config = ConfigStack.load(["default"]).resolve(
        ModelNames.STEEL,
        {"model_switches": {"scenarios": ["first"]}},
        {"model_switches": {"scenarios": ["second"]}},
    )

    assert config["model_switches"]["scenarios"] == ["second"]


def test_path_overrides_are_resolved():
    config = ConfigStack.load(["default"]).resolve(ModelNames.STEEL, {"export": {"path": "out"}})

    assert config["export"]["path"] == str(Path.cwd() / "out")


def test_unknown_override_is_rejected():
    with pytest.raises(ValueError, match="misspelled"):
        ConfigStack.load(["default"]).resolve(ModelNames.STEEL, {"export": {"misspelled": True}})


def test_sections_are_ordered_base_then_model(tmp_path):
    copy_default_config(tmp_path)
    (tmp_path / "extra.toml").write_text(
        '[steel.model_switches]\nscenarios = ["x"]\n', encoding="utf-8"
    )

    stack = ConfigStack.load(["default", "extra"], tmp_path)
    sections = stack.sections(ModelNames.STEEL)

    assert len(sections) == 4
    assert sections[0] is stack.layers[0].section("base")
    assert sections[3] == {"model_switches": {"scenarios": ["x"]}}


def test_matrix_is_not_part_of_the_config(tmp_path):
    copy_default_config(tmp_path)
    (tmp_path / "batch.toml").write_text('[[batch_matrix]]\nmodel = ["steel"]\n', encoding="utf-8")

    config = load_config(["default", "batch"], ModelNames.STEEL, config_dir=tmp_path)

    assert "batch_matrix" not in config
