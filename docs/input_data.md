# Input data

## Processing

The following paragraph is adapted from Section 2.6 of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

The entire data-processing workflow, from raw data to standardized MFA inputs, is implemented in the open-source R package [mrmfa](https://github.com/pik-piam/mrmfa) [@mrmfa], ensuring full reproducibility and transparency while facilitating continuous improvement. The package builds on [madrat](https://github.com/pik-piam/madrat) [@madrat], a package for transparent and reproducible input data processing developed at PIK, and uses other input data packages from the Potsdam Integrated Assessment Modelling (piam) framework. It brings the raw data into the form used by the MFA. This includes, for example, combining different data sources into one set, filling regional gaps, interpolating in time where necessary, and formatting. It first processes all input data at the level of 249 countries and subsequently aggregates them into larger regions based on a single mapping file. The MFA itself is fully agnostic to the regional aggregation, making it straightforward to implement alternative regional configurations.

## Availability

A subset of the processed input data is published on [Zenodo](https://doi.org/10.5281/zenodo.18019915). Some data sources are proprietary or cannot be shared and are therefore not included. The full input data is currently only available to users with access to the PIK cluster (see the [instructions for PIK cluster users](index.md#access-via-the-pik-cluster)).

## Input data in REMIND-MFA

The input data consists of two parts:

- **Dimension files** define the items of each dimension (e.g. the end-use categories or polymers). They are part of the repository and stored in `data_in/dimensions/<model>/`.
- **Parameter files** contain the exogenous parameters, such as historical production, trade, lifetimes, or end-use splits. They are `.cs4r` files (CSV files with header lines starting with `*`) produced by mrmfa. Their names are prefixed by the first two letters of the model, e.g. `st_` for steel, `pl_` for plastics, and `ce_` for cement. They are not part of the repository.

The parameter files are shipped as madrat output archives named `rev<revision>_<regions>_<hash>_mfa.tgz`. The archive is selected by two configuration keys:

| Key | Description |
|-----|-------------|
| `input.input_data_revision` | Revision of the input data, corresponding to `rev<revision>` in the archive name. |
| `input.region_mapping` | Region mapping, corresponding to `<regions>` in the archive name, e.g. `h12`. |

The folder containing the archives is given by the configuration key `input.madrat_output_path` or, if this is not set, by the environment variable `MADRAT_OUTPUTFOLDER`. The environment variable can also be set in a `.env` file in the main directory of the repository.

On the first model run, and whenever the configured revision or region mapping changes, the matching archive is extracted into `data_in/parameters/`. The extracted revision and region mapping are recorded in the files `rev.txt` and `regions.txt` in that folder, so that extraction is only repeated if the configuration changes. Setting `input.force_extract_tgz = true` forces a new extraction. If a matching validation archive (`rev<revision>_<regions>_<hash>_validationmfa.tgz`) exists, it is extracted into `data_in/validation/`; it is not required for model runs.

Two further folders in `data_in/` are git submodules:

- `data_in/legacy/` contains legacy parameter files. If a parameter file is missing in `data_in/parameters/`, the corresponding file from `data_in/legacy/input_data/` is used instead, and a warning is issued.
- `data_in/piam_mappings/` contains the region mappings of the [piamMappings](https://github.com/pik-piam/piamMappings) repository. They are used to resolve aggregate regions in the scenario files (see [Configuration](config.md#scenario-configuration)).

The script `scripts/fetch_from_hpc.py` copies madrat output archives (`mfa-archive`) or the source data of mrmfa and mrindustry (`mrmfa-sources`, `mrindustry-sources`) from the PIK cluster to a local machine.
