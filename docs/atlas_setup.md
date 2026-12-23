# Running REMIND-MFA coupled with ATLAS-Trade

## Requirements

- [uv](https://docs.astral.sh/uv/) and [pixi](https://pixi.sh)
- A GAMS license
- Data:
    - the REMIND-MFA input archive `rev<version>_h12_<hash>_mfa.tgz`
    - the archive of the REMIND-MFA legacy data
    - the ATLAS raw-data folder

## Setup

```bash
git clone -b transience-publication https://github.com/pik-piam/remind-mfa.git
cd remind-mfa
git submodule update --init ATLAS-Trade ATLAS_Trade_data_pipeline data_in/piam_mappings
uv sync
(cd ATLAS-Trade && pixi install && pixi run gamspy install license <your-access-code>)
(cd ATLAS_Trade_data_pipeline && pixi install)
tar -xzf remind_mfa_legacy.tgz -C data_in/legacy
```

Create a `.env` file in the repository root:

```bash
MADRAT_OUTPUTFOLDER=/path/to/folder/containing/the/mfa/archive
ATLAS_RAW_DATA=/path/to/ATLAS_raw_data
```

## Run

Run the complete MFA-ATLAS-MFA coupling:

```bash
uv run atlas.py couple --model steel
uv run atlas.py couple --model plastics
```

`couple` runs MFA with `default,atlas_run1`, copies demand to the data pipeline, runs the ATLAS data pipeline, calibration, validation, and the ATLAS future model, transfers the resulting trade, then runs MFA
with `default,atlas_run2`. Results are written to `data_out/`. The method is described in [Coupling with the ATLAS-Trade model](transience.md#coupling-with-the-atlas-trade-model).

The ATLAS data pipeline builds the inputs of steel and plastics together, so it always needs the
current MFA exports of both models. `couple` therefore runs the first MFA stage and copies the
demand for both models, whichever model is coupled.

Each stage can also be retried or run independently:

```bash
# Run the first MFA stage, for both models
uv run atlas.py run-mfa --model steel --stage one
uv run atlas.py run-mfa --model plastics --stage one

# Copy the generated demand trajectories of both models to the ATLAS data pipeline
uv run atlas.py copy-demands --model steel
uv run atlas.py copy-demands --model plastics

# Run the ATLAS data pipeline to generate trade flows
uv run atlas.py preprocess
uv run atlas.py calibrate --model steel
uv run atlas.py validate --model steel
uv run atlas.py future --model steel

# Copy the generated trade flows back to REMIND-MFA
uv run atlas.py copy-trade --model steel

# Run the second MFA stage with the new trade flows
uv run atlas.py run-mfa --model steel --stage two
```

`future` and `couple` accept a few options to control the ATLAS variant, source of the supply curves etc. See `uv run atlas.py future --help` for details. If you pass any of these options, you must also pass them to `copy-trade` so that the correct ATLAS cache is read.

### Selecting the supply curve scenario

The steel supply curves can be shifted by the production costs of FORECAST-Sites (see
[Steel supply cost curves from FORECAST-Sites](transience.md#selecting-the-forecast-sites-scenario-in-the-coupling) for the options).
The scenario is set with `--grey-supply-source`, for example:

```bash
uv run atlas.py couple --model steel --grey-supply-source steel_iq-mic3_policy
```

or, for the ATLAS step only:

```bash
uv run atlas.py future --model steel --share-mode single-fossil --grey-supply-source steel_iq-mic3_policy
uv run atlas.py copy-trade --model steel
```

## For maintainers: creating the archives

```bash
mkdir atlas_coupling_data
MADRAT_OUTPUTFOLDER=atlas_coupling_data uv run scripts/fetch_from_hpc.py mfa-archive --config default <hpc>
git -C data_in/legacy archive --format=tar.gz -o ../../atlas_coupling_data/remind_mfa_legacy.tgz HEAD
```
