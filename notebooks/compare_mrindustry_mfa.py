import marimo

__generated_with = "0.23.16"
app = marimo.App(width="medium")


@app.cell
def _():
    from pathlib import Path

    import marimo as mo
    import pandas as pd
    import plotly.express as px

    from remind_mfa.common.madrat_files import (
        MadratFiles,
        madrat_output_folder,
        region_mapping,
    )

    return MadratFiles, Path, madrat_output_folder, mo, pd, px, region_mapping


@app.cell
def _(mo):
    mo.md("""
    # Compare the mrindustry export of the MFAs with REMIND input data

    Production in Gt/yr, aggregated to the regions of the REMIND input data. Steel layers:

    - **MFA**: the mrindustry export of a steel run, mapped to the REMIND variables as mrindustry
      does it: `ue_steel_primary = bof + eaf_dri`, `ue_steel_secondary = eaf_scrap`.
    - **REMIND input (f_fedemandInd)**: the old mrindustry projections after the post-processing
      of `calcFeDemandIndustry`.
    - **mrindustry legacy (raw)**: the projections of mrindustry's `calcSteel_Projections` before
      that post-processing, see `scripts/export_mrindustry_legacy_steel.R`.
    - **worldsteel history**: production by process, with mrindustry's definitions
      `primary = BOF + OHF + DRI` and `secondary = max(0, EAF - DRI)` per country, both scaled
      to the total crude steel production as mrindustry does it.

    Total is primary + secondary, i.e. crude steel before forming losses.
    """)
    return


@app.cell
def _(MadratFiles, Path, madrat_output_folder, mo):
    repo_root = next(
        path for path in (Path.cwd(), *Path.cwd().parents) if (path / "pyproject.toml").exists()
    )
    madrat_output_dir = madrat_output_folder(repo_root)

    remind_inputs = sorted(
        [*madrat_output_dir.glob("*_remind.tgz"), *madrat_output_dir.glob("*_remind")],
        key=lambda path: path.stat().st_mtime,
    )
    mo.stop(
        not remind_inputs,
        mo.callout(
            mo.md(
                f"No `*_remind.tgz` archive found in `{madrat_output_dir}`. Run "
                "`uv run scripts/fetch_from_hpc.py remind-archive --config default <hpc>` "
                "to copy the archive from the HPC."
            ),
            kind="danger",
        ),
    )
    archive_picker = mo.ui.dropdown(
        options={path.name: MadratFiles(path) for path in remind_inputs},
        value=remind_inputs[-1].name,
        label="REMIND input data",
    )
    archive_picker
    return archive_picker, madrat_output_dir, repo_root


@app.cell
def _(archive_picker, region_mapping):
    remind_files = archive_picker.value
    remind_data = remind_files.read_many(
        [
            "f_fedemandInd.cs4r",
            "p37_steel_secondary_max_share.cs4r",
            "p37_clinker-to-cement-ratio.cs4r",
        ]
    )
    iso_to_remind = region_mapping(remind_files)
    remind_regions = sorted(iso_to_remind.unique())
    return iso_to_remind, remind_data, remind_regions


@app.cell
def _(iso_to_remind, mo, pd, remind_regions):
    def to_remind_regions(data: pd.DataFrame, label: str) -> pd.DataFrame:
        """Sum the values of countries into REMIND regions; keep data on REMIND regions.

        Countries outside of the region mapping are dropped with a warning.
        """
        regions = set(data["Region"])
        if regions <= set(remind_regions):
            return data
        mapping = iso_to_remind.to_dict()
        # Belgium-Luxembourg, reported together in worldsteel
        mapping["blx"] = mapping.get("BEL")
        unmapped = sorted(region for region in regions if not mapping.get(region))
        if unmapped:
            print(f"{label}: dropped regions without REMIND region: {', '.join(unmapped)}")
        mapped = data.assign(Region=data["Region"].map(mapping)).dropna(subset=["Region"])
        keys = [column for column in data.columns if column != "value"]
        return mapped.groupby(keys, as_index=False)["value"].sum()

    def exported_runs(data_root, marker: str) -> dict:
        """mrindustry export folders under data_out containing the marker file, newest first."""
        folders = sorted(
            (path.parent for path in data_root.glob(f"**/mrindustry/{marker}")),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        return {str(folder.relative_to(data_root)): folder for folder in folders}

    def missing_callout(text: str):
        return mo.callout(mo.md(text), kind="warn")

    return exported_runs, missing_callout, to_remind_regions


@app.cell
def _(exported_runs, mo, repo_root):
    steel_runs = exported_runs(repo_root / "data_out", "steel_production_total.csv")
    cement_runs = exported_runs(repo_root / "data_out", "cement_production.csv")
    steel_run_picker = mo.ui.dropdown(
        options=steel_runs,
        value=next(iter(steel_runs), None),
        label="Steel MFA export",
    )
    cement_run_picker = mo.ui.dropdown(
        options=cement_runs,
        value=next(iter(cement_runs), None),
        label="Cement MFA export",
    )
    mo.vstack([steel_run_picker, cement_run_picker])
    return cement_run_picker, steel_run_picker


@app.cell
def _(pd, remind_data):
    # Gt/yr
    _fedemand = remind_data["f_fedemandInd.cs4r"].rename(
        columns={"year": "Time", "region": "Region", "dim1": "Scenario", "dim2": "Variable"}
    )
    _steel = _fedemand[_fedemand["Variable"].isin(["ue_steel_primary", "ue_steel_secondary"])]
    remind_steel = pd.concat(
        [
            _steel,
            _steel.groupby(["Time", "Region", "Scenario"], as_index=False)["value"]
            .sum()
            .assign(Variable="ue_steel_total"),
        ]
    ).assign(Source="REMIND input (f_fedemandInd)")
    remind_secondary_max_share = remind_data["p37_steel_secondary_max_share.cs4r"].rename(
        columns={"year": "Time", "region": "Region", "dim1": "Scenario"}
    )
    return remind_secondary_max_share, remind_steel


@app.cell
def _(missing_callout, pd, steel_run_picker, to_remind_regions):
    mfa_steel_dir = steel_run_picker.value
    mfa_steel = None
    mfa_steel_message = None
    if mfa_steel_dir is None:
        mfa_steel_message = missing_callout(
            "No steel export for mrindustry found under `data_out`. Run "
            "`uv run remind-mfa --config default --config ci --config mrindustry --model steel`."
        )
    else:
        _production = pd.concat(
            pd.read_csv(mfa_steel_dir / f"{_variable}.csv")
            .rename(columns={_variable: "value"})
            .assign(Variable=_variable)
            for _variable in (
                "steel_production_total",
                "steel_production_secondary",
                "steel_production_bof",
                "steel_production_eaf_scrap",
                "steel_production_eaf_dri",
            )
        )
        _production["value"] = _production["value"] / 1e9  # t/yr -> Gt/yr
        _wide = to_remind_regions(_production, "MFA steel production").pivot_table(
            index=["Time", "Region"], columns="Variable", values="value", aggfunc="sum"
        )
        # The equations of mrindustry
        _wide["ue_steel_secondary"] = _wide["steel_production_secondary"]
        _wide["ue_steel_primary"] = (
            _wide["steel_production_total"] - _wide["steel_production_secondary"]
        )
        _wide["ue_steel_total"] = _wide["steel_production_total"]

        _scrap = (
            pd.read_csv(mfa_steel_dir / "steel_scrap.csv")
            .groupby(["Time", "Region"], as_index=False)["steel_scrap"]
            .sum()
            .rename(columns={"steel_scrap": "value"})
            .assign(Variable="steel_scrap")
        )
        _scrap["value"] = _scrap["value"] / 1e9
        mfa_steel = pd.concat(
            [
                _wide.reset_index()
                .melt(id_vars=["Time", "Region"], var_name="Variable", value_name="value")
                .dropna(subset="value"),
                to_remind_regions(_scrap, "MFA steel scrap"),
            ]
        ).assign(Source="MFA")
    mfa_steel_message
    return (mfa_steel,)


@app.cell
def _(madrat_output_dir, missing_callout, pd, repo_root, to_remind_regions):
    legacy_path = madrat_output_dir / "mrindustry_legacy_steel_projections.csv"
    legacy_steel = None
    legacy_message = None
    if legacy_path.exists():
        _legacy = pd.read_csv(legacy_path).rename(
            columns={
                "region": "Region",
                "year": "Time",
                "scenario": "Scenario",
                "variable": "Variable",
            }
        )
        _legacy["value"] = _legacy["value"] / 1e9  # t/yr -> Gt/yr
        _legacy = to_remind_regions(_legacy, "mrindustry legacy")
        legacy_steel = pd.concat(
            [
                _legacy,
                _legacy.groupby(["Time", "Region", "Scenario"], as_index=False)["value"]
                .sum()
                .assign(Variable="ue_steel_total"),
            ]
        ).assign(Source="mrindustry legacy (raw)")
    else:
        legacy_message = missing_callout(
            f"`{legacy_path}` not found, the raw mrindustry projections are not shown. "
            "Create it from an mrindustry checkout from before the steel projections were "
            "removed:\n\n"
            "```bash\n"
            "git -C <mrindustry repo> archive 6822fcdd | tar -x -C <mrindustry-legacy>\n"
            f"Rscript {repo_root / 'scripts/export_mrindustry_legacy_steel.R'} "
            "<mrindustry-legacy>\n"
            "```"
        )
    legacy_message
    return (legacy_steel,)


@app.cell
def _(madrat_output_dir, missing_callout, pd, repo_root, to_remind_regions):
    worldsteel_path = madrat_output_dir / "mrindustry_worldsteel_production_by_process.csv"
    worldsteel = None
    worldsteel_message = None
    if worldsteel_path.exists():
        _raw = pd.read_csv(worldsteel_path).rename(
            columns={"region": "Region", "year": "Time", "variable": "Variable"}
        )
        _raw["value"] = _raw["value"] / 1e9  # t/yr -> Gt/yr
        _processes = ["BOF", "OHF", "EAF", "DRI"]
        _wide = (
            _raw.pivot_table(
                index=["Time", "Region"], columns="Variable", values="value", aggfunc="sum"
            )
            .reindex(columns=[*_processes, "Total"])
            .fillna(0)
        )
        # mrindustry's definitions, per country before the aggregation, scaled to the total
        # crude steel production like mrindustry does
        _primary = _wide["BOF"] + _wide["OHF"] + _wide["DRI"]
        _secondary = (_wide["EAF"] - _wide["DRI"]).clip(lower=0)
        _scaling = _wide["Total"] / (_primary + _secondary).where(lambda total: total != 0)
        _wide["ue_steel_primary"] = _primary * _scaling
        _wide["ue_steel_secondary"] = _secondary * _scaling
        _wide["ue_steel_total"] = _wide["ue_steel_primary"] + _wide["ue_steel_secondary"]
        _wide = _wide.drop(columns="Total").rename(
            columns={_process: f"worldsteel_{_process}" for _process in _processes}
        )
        worldsteel = to_remind_regions(
            _wide.reset_index().melt(
                id_vars=["Time", "Region"], var_name="Variable", value_name="value"
            ),
            "worldsteel",
        ).assign(Source="worldsteel history")
    else:
        worldsteel_message = missing_callout(
            f"`{worldsteel_path}` not found, the worldsteel history is not shown. "
            f"`{repo_root / 'scripts/export_mrindustry_legacy_steel.R'}` writes it next to "
            "the legacy projections."
        )
    worldsteel_message
    return (worldsteel,)


@app.cell
def _(legacy_steel, mfa_steel, pd, remind_steel, worldsteel):
    # Gt/yr. Layers without scenario (MFA, history) hold for all scenarios.
    steel_layers = pd.concat(
        [
            layer
            for layer in (remind_steel, legacy_steel, mfa_steel, worldsteel)
            if layer is not None
        ]
    )
    return (steel_layers,)


@app.cell
def _(mo, remind_data, remind_regions):
    _scenarios = sorted(remind_data["f_fedemandInd.cs4r"]["dim1"].unique())
    scenario_picker = mo.ui.dropdown(
        options=_scenarios,
        value="SSP2" if "SSP2" in _scenarios else _scenarios[0],
        label="Scenario",
    )
    region_picker = mo.ui.dropdown(
        options=remind_regions,
        value=remind_regions[0],
        label="Region",
    )
    mo.hstack([scenario_picker, region_picker], justify="start")
    return region_picker, scenario_picker


@app.cell
def _(region_picker, scenario_picker, steel_layers):
    scenario = scenario_picker.value
    region = region_picker.value
    _layers = steel_layers[steel_layers["Region"] == region]
    steel_selection = _layers[
        _layers["Scenario"].isna() | (_layers["Scenario"] == scenario)
    ].sort_values("Time")
    return region, scenario, steel_selection


@app.cell
def _(px, region, scenario, steel_selection):
    px.line(
        steel_selection[
            steel_selection["Variable"].isin(
                ["ue_steel_total", "ue_steel_primary", "ue_steel_secondary"]
            )
        ],
        x="Time",
        y="value",
        color="Source",
        facet_row="Variable",
        category_orders={"Variable": ["ue_steel_total", "ue_steel_primary", "ue_steel_secondary"]},
        markers=True,
        height=900,
        labels={"value": "Gt/yr"},
        title=f"Crude steel production for {scenario} ({region})",
    ).update_yaxes(matches=None)
    return


@app.cell
def _(px, region, steel_selection):
    px.line(
        steel_selection[
            steel_selection["Variable"].str.startswith(("steel_production_", "worldsteel_"))
        ],
        x="Time",
        y="value",
        color="Variable",
        line_dash="Source",
        markers=True,
        labels={"value": "Gt/yr"},
        title=f"Steel production by route, MFA export and worldsteel ({region})",
    )
    return


@app.cell
def _(pd, region, remind_secondary_max_share, scenario, steel_selection):
    _wide = steel_selection.pivot_table(
        index=["Time", "Source"], columns="Variable", values="value", aggfunc="sum"
    )
    _total = _wide["ue_steel_total"]
    _shares = (
        (_wide["ue_steel_secondary"] / _total.where(_total != 0))
        .rename("value")
        .reset_index()
        .dropna()
    )
    _shares["Source"] = _shares["Source"] + ": secondary / total"
    _max_share = remind_secondary_max_share[
        (remind_secondary_max_share["Region"] == region)
        & (remind_secondary_max_share["Scenario"] == scenario)
    ][["Time", "value"]].assign(Source="REMIND input: p37_steel_secondary_max_share")
    steel_secondary_shares = pd.concat([_shares, _max_share]).sort_values("Time")
    return (steel_secondary_shares,)


@app.cell
def _(px, region, scenario, steel_secondary_shares):
    px.line(
        steel_secondary_shares,
        x="Time",
        y="value",
        color="Source",
        markers=True,
        labels={"value": "share"},
        title=f"Secondary steel share for {scenario} ({region})",
    )
    return


@app.cell
def _(px, region, steel_selection):
    px.line(
        steel_selection[steel_selection["Variable"] == "steel_scrap"],
        x="Time",
        y="value",
        markers=True,
        labels={"value": "Gt/yr"},
        title=f"MFA steel scrap ({region})",
    )
    return


@app.cell
def _(cement_run_picker, missing_callout, pd, to_remind_regions):
    mfa_cement_dir = cement_run_picker.value
    mfa_cement = None
    cement_message = None
    if mfa_cement_dir is None:
        cement_message = missing_callout(
            "No cement export for mrindustry found under `data_out`. Run "
            "`uv run remind-mfa --config default --config ci --config mrindustry --model cement`."
        )
    else:
        _production = pd.read_csv(mfa_cement_dir / "cement_production.csv").rename(
            columns={"cement_production": "value"}
        )
        _production["value"] = _production["value"] / 1e9  # t/yr -> Gt/yr
        _clinker = _production.merge(
            pd.read_csv(mfa_cement_dir / "cement_clinker_ratio.csv"), on=["Time", "Region"]
        )
        # Production-weighted clinker ratio of the REMIND regions
        _clinker["value"] = _clinker["value"] * _clinker["cement_clinker_ratio"]
        _clinker = to_remind_regions(_clinker.drop(columns="cement_clinker_ratio"), "MFA clinker")
        _production = to_remind_regions(_production, "MFA cement production")
        _clinker = _clinker.merge(_production, on=["Time", "Region"], suffixes=("", "_production"))
        _clinker["value"] = _clinker["value"] / _clinker.pop("value_production").where(
            lambda production: production != 0
        )
        mfa_cement = pd.concat(
            [
                _production.assign(Variable="cement production (Gt/yr)"),
                _clinker.assign(Variable="clinker ratio"),
            ]
        ).assign(Source="MFA")
    cement_message
    return (mfa_cement,)


@app.cell
def _(mfa_cement, pd, region, remind_data, scenario):
    _fedemand = remind_data["f_fedemandInd.cs4r"]
    _clinker = remind_data["p37_clinker-to-cement-ratio.cs4r"]
    _remind_cement = pd.concat(
        [
            _fedemand[(_fedemand["dim1"] == scenario) & (_fedemand["dim2"] == "ue_cement")]
            .drop(columns=["dim1", "dim2"])
            .assign(Variable="cement production (Gt/yr)"),
            _clinker.assign(Variable="clinker ratio"),
        ]
    ).rename(columns={"year": "Time", "region": "Region"})
    cement_selection = pd.concat(
        [
            _remind_cement.assign(Source="REMIND input"),
            *([mfa_cement] if mfa_cement is not None else []),
        ]
    )
    cement_selection = cement_selection[cement_selection["Region"] == region].sort_values("Time")
    return (cement_selection,)


@app.cell
def _(cement_selection, px, region, scenario):
    px.line(
        cement_selection,
        x="Time",
        y="value",
        color="Source",
        facet_row="Variable",
        markers=True,
        height=600,
        title=f"Cement production and clinker ratio for {scenario} ({region})",
    ).update_yaxes(matches=None)
    return


if __name__ == "__main__":
    app.run()
