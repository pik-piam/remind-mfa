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

```bash
uv run atlas.py couple --model steel
uv run atlas.py couple --model plastics
```

Results are written to `data_out/`.

## For maintainers: creating the archives

```bash
mkdir atlas_coupling_data
MADRAT_OUTPUTFOLDER=atlas_coupling_data uv run scripts/fetch_from_hpc.py mfa-archive --config default <hpc>
git -C data_in/legacy archive --format=tar.gz -o ../../atlas_coupling_data/remind_mfa_legacy.tgz HEAD
```
