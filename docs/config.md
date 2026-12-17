# Configuration

## General configuration

Model runs are configured by TOML files in the `config` folder. A configuration has a
complete shared `[base]` table and optional top-level `[plastics]`, `[steel]`, and
`[cement]` tables that override the base for that material.

Run one material with the default configuration using:

```shell
uv run remind_mfa --config default --model steel
```

Repeat `--config` to apply partial overlay files:

```shell
uv run remind_mfa --config default --config local --model all
```

In this case, all `base` sections are recursively merged in command-line order, as are all sections
for the selected material. The resulting material configuration is then applied over
the resulting base configuration. Consequently, material-specific values always win
over base values, even if a base value came from a later file.

If `remind_mfa` is run without arguments, the configuration files and the model are selected interactively. Environment variables, such as `MADRAT_OUTPUTFOLDER`, can be set in a `.env` file in the main directory of the repository.

The repository contains the following configuration files:

| File | Purpose |
|------|---------|
| `default.toml` | Complete default configuration; should always be the first layer |
| `ci.toml` | Headless runs for continuous integration: figures are exported as interactive HTML files instead of being shown |
| `hpc.toml` | Headless runs on the PIK cluster: figures are saved as static images instead of being shown |
| `mrindustry.toml` | Runs at country-level resolution until 2150 with export for the R package mrindustry |
| `update_docs.toml` | Regenerates the automatically generated parts of this documentation |

Other configuration files, e.g. `config/local.toml` for personal settings, are ignored by git.

## Batch runs

A configuration file may contain `[[batch_matrix]]` tables in addition to the usual `[base]`
and material tables. Each `[[batch_matrix]]` table defines a full Cartesian product of runs.
Its keys have the same structure as the merged configuration, i.e. without a `base` or material
level, and every value is a list of the values to run. The key `model` selects the materials.
For example, a file `config/ssp_regions.toml`:

```toml
[base]
    [base.export]
        prefix = "ssp_regions"

[[batch_matrix]]
model = ["steel", "cement", "plastics"]
model_switches.scenarios = ["SSP1", "SSP2", "SSP3", "SSP4", "SSP5"]
input.region_mapping = ["h12"]

[[batch_matrix]]
model = ["steel", "cement", "plastics"]
model_switches.scenarios = ["SSP2"]
input.region_mapping = ["iso249"]
```

The file is passed like any other layer, and the matrix values are applied on top of the merged
configuration of all layers:

```shell
uv run remind_mfa --config default --config ssp_regions
```

Rules:

- At most one of the given configuration files may contain `[[batch_matrix]]` tables.
- Values that are lists themselves are given as a list of lists, e.g.
  `visualization.sankey.plotter_args.exclude_processes = [["sysenv"], []]`.
- `model_switches.scenarios` is not part of the product: every run of a matrix runs all listed
  scenarios, one after another, as it does outside of matrices.
- `--scenario` and `--bundle-export/--no-bundle-export` override the matrices too.
- `--model` restricts the matrices to the given model. Matrices without a `model` key run the
  models given with `--model` (prompted for if missing).

The outputs of all runs of a batch are bundled into one folder,
`<export.path>/<prefix>_batch/<prefix>_<model>_<scenario>_<region_mapping>[_<suffix>]`.
The suffix contains the values of matrix keys other than model, scenario and region mapping that
differ between the runs, so that every run has its own folder.

## Settings

The settings are grouped into the following sections:

- `input`: input data revision, region mapping, and paths (see [Input data](input_data.md)),
- `model_switches`: scenario, time horizon, regression function of the stock extrapolation (`stock_extrapolation_class_name`), and lifetime distribution (`lifetime_model_name`),
- `visualization`: which figures are created, and whether they are shown or saved, with plotly or matplotlib as plotting engine,
- `export`: output path and export formats, e.g. pickle, CSV, IAMC reporting, or the mrindustry export.

The following table lists the settings common to all models with their types, default values, and descriptions:

{% include-markdown "plastics/config_schema.md" %}

## Scenario configuration

The folder `config/scenarios` contains the scenario definitions. The scenario framework allows simple variation of input parameters. A set of scenario parameters is defined for all models in `common_definition.py` and for each model in `<model>_definition.py`. Their values are set in one CSV file per scenario, e.g. `SSP2.csv`. The scenarios are selected with the configuration key `model_switches.scenarios` or the `--scenario` option; each of them runs in its own model run. A scenario parameter only affects the future; anything that influences the historical years is a model assumption.

Scenarios inherit from each other, as defined in `inheritance.csv`: all SSP scenarios inherit from `BASE`, which holds the default values and is not run directly, while the circular economy scenarios `SSP1_CE` and `SSP2_CE` inherit from `SSP1` and `SSP2`, respectively. A scenario file therefore only contains the parameters that differ from its parent. For example, `SSP1_CE` applies `BASE.csv`, then `SSP1.csv`, then `SSP1_CE.csv`.

Each row of a scenario file sets one parameter, with the columns `parameter`, `value`, `models` (the models the row applies to), `index` (the dimension items to set, e.g. `"{Region: EUR}"`), `extra` (auxiliary values, e.g. the target year and type of an extrapolation), and `description`. Regions in `index` may also be aggregate regions of the current region mapping, e.g. `EUR` in an `eu21` run, which are resolved with the region mappings in `data_in/piam_mappings`. Many scenario parameters are extrapolated from their historical values towards a scenario target in a given year.

A detailed description of the file format, the extrapolation of parameters, and how to define new scenario parameters is given in [`config/scenarios/README.md`](https://github.com/pik-piam/remind-mfa/blob/main/config/scenarios/README.md).

### Scenario parameters

The scenario parameters common to all models are listed below. The model-specific scenario parameters are listed on the pages of the [plastics](plastics.md#scenario-parameters), [steel](steel.md#scenario-parameters), and [cement](cement.md#scenario-parameters) models.

{% include-markdown "common/scenario_parameters.md" %}
