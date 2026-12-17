# Code Structure

## Source Code

The source code is in the folder `remind_mfa`. It is written in Python and builds on the [flodym](flodym.md) library. It contains the command line interface (`cli`), one folder for common routines (`common`), and one folder per material model (`plastics`, `steel`, `cement`).

### Material models

Each material model consists of two MFA systems (see [Methodology](methodology.md#model-steps)):

- a **historical** MFA system, a reduced system driven by historical production data, which computes the historical build-up of the in-use stock, and
- a **future** (prospective) MFA system, the full stock-driven system, which computes all flows from the extrapolated in-use stock.

For each material, responsibilities are divided into separate files as follows:

| File | Content |
|------|---------|
| `<model>_definition.py` | Definitions of the dimensions, processes, flows, stocks, trades, and parameters of the MFA systems, and of the scenario parameters |
| `<model>_mfa_system_historical.py` | Computing routines of the historical MFA system |
| `<model>_mfa_system_future.py` | Computing routines of the future MFA system |
| `<model>_model.py` | Model management: reading input data, preparing parameters, initialising the MFA systems, stock extrapolation, and calls to compute, visualisation, and export routines |
| `<model>_config.py` | Model-specific configuration options |
| `<model>_mappings.py` | Display names of variables and dimension items for visualisation and documentation |
| `<model>_visualization.py` | Visualisation routines |
| `<model>_export.py` | Export routines for model outputs |

### Common routines

The folder `common` contains the base classes of the files listed above (`common_definition.py`, `common_mfa_system.py`, `common_model.py`, `common_config.py`, `common_mappings.py`, `common_visualization.py`, `common_export.py`), as well as the following modules:

| File | Content |
|------|---------|
| `common_data_reader.py` | Extraction of the input data archive and reading of dimension and parameter files (see [Input data](input_data.md)) |
| `config_loader.py`, `batch.py` | Loading and merging of the TOML configuration files, and batch runs (see [Configuration](config.md)) |
| `scenarios.py` | Reading of the scenario files and their inheritance |
| `parameter_extrapolation.py` | Extrapolation of scenario parameters into the future |
| `region_aggregation.py` | Region mappings and resolution of aggregate regions in the scenario files |
| `stock_extrapolation.py`, `fit_stocks.py`, `data_extrapolations.py` | In-use stock extrapolation: common regression, regional adaptation, and the available regression functions (see [Methodology](methodology.md#stock-extrapolation)) |
| `data_blending.py` | Blending functions and the transition smoothing (critically damped blend) |
| `trade.py`, `trade_extrapolation.py` | Trade data structures, balancing, and trade extrapolation (see [Methodology](methodology.md#trade)) |
| `price_driven_trade.py` | Early version of a price-sensitive trade module, currently not used |
| `assumptions_doc.py`, `docs_export.py` | Recording of model assumptions and generation of the documentation tables |
| `figure_index.py`, `run_comparison.py` | Index page of exported figures, and comparison of several model runs |

## Config Folder

The folder `config` contains the configuration files in TOML format and, in the subfolder `config/scenarios`, the scenario definitions in CSV format. The configuration options are described [here](config.md).

## Data Folders

- `data_in` contains the input data: the dimension files (`data_in/dimensions/<model>/`, part of the repository), the parameter files extracted from the input data archive (`data_in/parameters/`), and two git submodules with legacy input data and region mappings. See [Input data](input_data.md) for details.
- `data_out` stores all model exports and visualisations. It is not part of the repository.

## Further Folders

- `docs` contains this documentation. Parts of it are generated automatically from the model definitions (see the [installation instructions](index.md#documentation)).
- `scripts` contains one-off utilities, e.g. for fetching input data from the PIK cluster or comparing model runs.
- `notebooks` contains [marimo](https://marimo.io/) notebooks for data analysis.
- `tests` contains the tests, run with `uv run pytest`.
