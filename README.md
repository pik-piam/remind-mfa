# REMIND-MFA

REMIND-MFA is a global, top-down, economy-wide, stock-driven, prospective material flow analysis (MFA) model for the basic materials plastics, steel, and cement.
It derives regional demand scenarios for these materials from the gross domestic product (GDP) and population trajectories of the Shared Socioeconomic Pathways (SSPs), and computes the resulting flows along the life cycle: production, trade, use, end-of-life, and recycling.
It is designed to provide material demands and flows for the integrated assessment model [REMIND](https://github.com/remindmodel/remind), and to provide global context for the scenario analysis in the [TRANSIENCE](https://www.transience.eu/) project.

The model and its methods are described in the following preprint:

> Dürrwächter, J., Weiss, B., Schweiger, L., Hosak, M., Zhang, Q., Diez, T., Hoppe, J., Luderer, G., & Ueckerdt, F. (2026). *The material flow analysis model REMIND-MFA: Global demand scenarios and circular flows for plastics, steel, and cement.* Research Square preprint. [https://doi.org/10.21203/rs.3.rs-11566180/v1](https://doi.org/10.21203/rs.3.rs-11566180/v1)

REMIND-MFA has global coverage. By default, it runs in the 12 world regions of REMIND (region mapping `h12`). It can also run at the resolution of 249 countries (`iso249`), in 155 regions (`gtap155`), or in a 21-region variant with a finer resolution of Europe (`eu21`). Due to its flexible design and [madrat](https://github.com/pik-piam/madrat)-based data input, both regional and temporal resolution can be adapted easily.

## Installation

REMIND-MFA dependencies are managed with [uv](https://docs.astral.sh/uv/).

To install, clone the repository and run

```
uv sync
```

from the repository's main directory.
This installs the project together with some development dependencies.
For a minimal installation, you can run `uv sync --no-dev` instead.

For development, it may be convenient to check out the `flodym` repository in the same parent directory as `remind-mfa` and uncomment the `tool.uv.sources` section in `pyproject.toml` to point to the local `flodym` repository.
This will install `flodym` in editable mode, allowing you to use and test local changes to `flodym`.

If you prefer `pip`, you can still use it as a fallback:

```
python -m pip install .
```

## Run

The basic model run command is

```shell
uv run remind_mfa [options]
```

or, without `uv`,

```shell
python -m remind_mfa [options]
```

For an example model execution, run

```shell
uv run remind_mfa --config default --model steel
```

from the main directory. Configuration names resolve to TOML files below `config`, so
`default` selects `config/default.toml`. Repeat `--config` to stack configurations in
order, with later files overriding earlier files:

```shell
uv run remind_mfa --config default --config local --model all
```

Here, `local` stands for a configuration file `config/local.toml` that you create yourself.

See the
[configuration documentation](docs/config.md) for the file layout and merge rules.

To run several configurations at once, e.g. all SSP scenarios, add `[[batch_matrix]]` tables to
a configuration file; see the
[batch run documentation](docs/config.md#batch-runs).

You can also simply run `remind_mfa` without arguments, in which case you will be prompted to select a configuration and a material.

## Input data

A subset of the input data is published on [Zenodo](https://doi.org/10.5281/zenodo.18019915). Some data sources are proprietary and cannot be shared, so **the full input data is currently only available to users with access to the PIK cluster**.

The input data is processed with the R package [mrmfa](https://github.com/pik-piam/mrmfa) and provided as a madrat output archive. On the first run, the archive matching the configured input data revision and region mapping is extracted automatically into `data_in/parameters`. See the [input data documentation](docs/input_data.md) for details.

The region mappings, which are used to resolve aggregate regions in the scenario files, are contained in a git submodule. Initialize it with
```bash
git submodule update --init data_in/piam_mappings
```

### Access via the PIK cluster

If you have access to the PIK cluster, you can obtain the full input data as follows:
- Initialize the git submodule containing legacy input data:
```bash
git submodule update --init data_in/legacy
```
- Set the configuration key `input.madrat_output_path` or the environment variable `MADRAT_OUTPUTFOLDER` to the folder where the madrat output archives are stored (it can be a relative path), e.g., `export MADRAT_OUTPUTFOLDER=madrat_output`. The configuration key takes precedence. You can also set the environment variable in a `.env` file in the main directory of the repository.
- If you're not running remind-mfa on the cluster, but still have ssh access to it, copy the madrat output data to the local madrat folder by running
```bash
uv run scripts/fetch_from_hpc.py mfa-archive --config default <hpc>
```
where `<hpc>` is the ssh address/alias of the PIK cluster, e.g., `username@hpc.pik-potsdam.de` (with your PIK user name).
Alternatively, you can also use `uv run scripts/fetch_from_hpc.py mrmfa-sources <hpc>` to copy the input data for `mrmfa` from the cluster to your local machine, and then run `mrmfa` locally to generate the madrat output data.
Similarly, `uv run scripts/fetch_from_hpc.py mrindustry-sources <hpc>` copies the input data for `mrindustry`, as listed in [`inst/mrindustry_sources.csv`](https://github.com/pik-piam/mrindustry/blob/main/inst/mrindustry_sources.csv) of `mrindustry`.

## Results

The model results of the preprint are published on [Zenodo](https://doi.org/10.5281/zenodo.23804452). They cover the years 2025 to 2100 for both the REMIND 12-region aggregation and country-level resolution.

### Use the results in REMIND

The results of REMIND-MFA are a source of the R package [`mrindustry`](https://github.com/pik-piam/mrindustry), which contributes to the input data of REMIND. To use new results in REMIND, you need access to the PIK cluster:

0. Commit your code changes to the MFA (this is not strictly necessary, but makes a few steps below easier)

1. Run all models with the `mrindustry` configuration:
   ```bash
   uv run remind-mfa --config default --config mrindustry --model all
   ```
   The results are written to `data_out/mrindustry_<version>_<hash>_batch`.
2. Upload the results to the cluster, where `<hpc>` is its ssh address/alias:
   ```bash
   uv run scripts/upload_to_hpc.py <hpc>
   ```
   The script asks which results to upload.
   Afterwards, the results are in the folder `/p/projects/rd3mod/inputdata/sources/MFA/<name>` on the cluster, where `name` combines the version with the commit info (e.g. `1.1.0-34a27471`).
   Use `--suffix` to choose another name.
3. Enter this name in [`inst/extdata/MFA_version.txt`](https://github.com/pik-piam/mrindustry/blob/main/inst/extdata/MFA_version.txt) of `mrindustry`.
4. Generate new input data for REMIND with this version of `mrindustry`, and set `cfg$inputRevision` in the REMIND configuration to its revision. Both are described in the REMIND tutorial [How to Update Input Data](https://github.com/remindmodel/remind/blob/develop/tutorials/06_Advanced_ChangeInputs.md#how-to-update-input-data).

## Documentation

<!-- docs-skip-start -->
The documentation is available at [remind-mfa.readthedocs.io](https://remind-mfa.readthedocs.io/).
<!-- docs-skip-end -->

### Re-generate documentation

The auto-generated documentation markdown files are updated automatically in each pull request.
To update them locally, run
```
uv run remind_mfa --config default --config update_docs --model all
```
This also updates the list of scenario parameters at the end of `config/scenarios/README.md`.

## How to cite

If you use REMIND-MFA, please cite the following preprint:

> Dürrwächter, J., Weiss, B., Schweiger, L., Hosak, M., Zhang, Q., Diez, T., Hoppe, J., Luderer, G., & Ueckerdt, F. (2026). *The material flow analysis model REMIND-MFA: Global demand scenarios and circular flows for plastics, steel, and cement.* Research Square preprint. [https://doi.org/10.21203/rs.3.rs-11566180/v1](https://doi.org/10.21203/rs.3.rs-11566180/v1)

## Questions / Problems

In case of questions / problems please open an issue at:

- [pik-piam/industry_issues](https://github.com/pik-piam/industry_issues/issues) if you are a PIAM member, or
- [pik-piam/remind-mfa](https://github.com/pik-piam/remind-mfa/issues) otherwise.

## Acknowledgements

We gratefully acknowledge funding from the TRANSIENCE project, grant number 101137606, funded by the European Commission within the Horizon Europe Research and Innovation Programme; from the Kopernikus-Projekt Ariadne through the German Federal Ministry of Education and Research (grant no. 03SFK5A0-2); from the PRISMA project funded by the European Commission within the Horizon Europe Research and Innovation Programme under grant agreement No. 101081604 (PRISMA); and from the WinIt project funded by the German Federal Ministry for Economic Affairs and Energy (grant no. 03KSV10a).
