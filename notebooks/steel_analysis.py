import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _(mo):
    mo.md("""
    # Worldsteel vs. BIR steel scrap data

    Compares steel scrap statistics from the two sources used by `mrmfa`:

    - **BIR** (Bureau of International Recycling, *World Steel Recycling in Figures*):
      scrap consumption by region 1998-2025 (Mt) and scrap share in crude steel
      production 2005-2023 (%). Read by `readBIR.R`.
    - **Worldsteel**: scrap consumption digitised from the Steel Statistical Yearbooks
      (`readWorldSteelDigitised.R`, per-country 1975-2008, global 1975-2008) and crude
      steel / EAF production from the online database (`readWorldSteelDatabase.R`,
      2002-2022), and end-of-life scrap availability by region 1990-2050
      (`WorldSteelParameters/scrap_availability.csv`).

    Data are read directly from the madrat source folder, applying the same unit
    conversions as the `mrmfa` read functions. Region aggregates are taken from the
    aggregate rows of the yearbook tables (which `toolCleanSteelRegions` drops), so the
    comparison is at BIR's regional resolution.
    """)
    return


@app.cell
def _():
    import os
    from pathlib import Path

    import marimo as mo
    import numpy as np
    import pandas as pd
    import plotly.express as px
    from dotenv import load_dotenv

    return Path, load_dotenv, mo, np, os, pd, px


@app.cell
def _(Path, load_dotenv, os):
    repo_root = next(
        (p for p in [Path.cwd(), *Path.cwd().parents] if (p / "pyproject.toml").exists()),
        Path.cwd(),
    )

    load_dotenv(repo_root / ".env")
    madrat_main_folder = Path(
        os.environ.get("MADRAT_MAINFOLDER", repo_root.parent / ".madrat")
    )
    sources_dir = madrat_main_folder / "sources"
    if not sources_dir.exists():
        raise FileNotFoundError(
            f"madrat source folder {sources_dir} does not exist. Set MADRAT_MAINFOLDER."
        )

    bir_dir = sources_dir / "BIR" / "v1.0"
    ws_digitised_dir = sources_dir / "WorldSteelDigitised" / "v1.0"
    ws_database_dir = sources_dir / "WorldSteelDatabase" / "v1.0"
    ws_parameters_dir = sources_dir / "WorldSteelParameters" / "v1.0"
    return bir_dir, ws_database_dir, ws_digitised_dir, ws_parameters_dir


@app.cell
def _(mo):
    mo.md("""
    ## BIR data
    """)
    return


@app.cell
def _(bir_dir, mo, pd):
    # BIR scrap consumption, unit Mt (see readBIR.R subtype "scrapConsumption")
    bir_consumption = (
        pd.read_excel(
            bir_dir / "BIR_ScrapConsumption_Ammended.xlsx",
            sheet_name="Data",
            skiprows=1,
        )
        .melt(id_vars="region", var_name="year", value_name="value")
        .astype({"year": int})
        .dropna(subset="value")
        .assign(source="BIR")
        .set_index(["region", "year"])
    )
    mo.ui.table(bir_consumption, label="BIR scrap consumption [Mt]")
    return (bir_consumption,)


@app.cell
def _(bir_dir, pd):
    # BIR scrap share in crude steel production.

    # BIR uses "EU28"/"South Korea" in the share sheet and "EU 28"/"Korea" in the
    # consumption sheet.
    _bir_region_alias = {"EU28": "EU 28", "South Korea": "Korea"}
    bir_share = (
        pd.read_excel(bir_dir / "BIR_ScrapShareProduction.xlsx", sheet_name="Data")
        .rename(columns={"Scrap share in production": "region"})
        .melt(id_vars="region", var_name="year", value_name="value")
        .astype({"year": int})
        .dropna(subset="value")
        .assign(source="BIR")
        .assign(region=lambda d: d["region"].replace(_bir_region_alias))
        .set_index(["region", "year"])
    )
    bir_share
    return (bir_share,)


@app.cell
def _(mo):
    mo.callout(
        mo.md(
            "The source sheet mixes percent (e.g. 55.8) and fractions (e.g. 0.562), so values below 1.0 are rescaled to percent."
        ),
        kind="danger",
    )
    return


@app.cell
def _(bir_share):
    bir_share[bir_share["value"] <= 1.0]
    return


@app.cell
def _(bir_share, mo):
    bir_share["value"] = bir_share["value"].where(
        bir_share["value"] > 1.0, bir_share["value"] * 100
    )
    mo.ui.table(bir_share, label="BIR scrap share in production [%]")
    return


@app.cell
def _(bir_consumption, bir_share, mo):
    only_bir_consumption = bir_consumption[~bir_consumption.index.isin(bir_share.index)]
    only_bir_share = bir_share[~bir_share.index.isin(bir_consumption.index)]
    mo.vstack(
        [
            mo.md("## Only BIR Consumption provided"),
            only_bir_consumption,
            mo.md("## Only BIR Share provided"),
            only_bir_share,
        ]
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Worldsteel yearbook data

    The yearbook tables for 2000-2008 report scrap consumption in Mt per
    country and per aggregate region (the earlier decades (1975-1998) are in kt and are
    not needed here because BIR starts in 2004). The global series 1975-2008 is in kt.
    """)
    return


@app.cell
def _(mo, pd, ws_digitised_dir):
    # Global scrap consumption 1975-2008, unit kt -> Mt
    ws_scrap_global = (
        pd.read_excel(
            ws_digitised_dir
            / "scrap_consumption"
            / "global_scrap_consumption_1975-2008.xlsx",
            sheet_name="Data",
        )
        .melt(id_vars="Year", var_name="year", value_name="value")
        .drop(columns="Year")
        .astype({"year": int})
        .dropna(subset="value")
        .assign(region="World", source="Worldsteel", value=lambda df: df["value"] / 1e3)
        .set_index(["region", "year"])
    )
    mo.ui.table(ws_scrap_global, label="Worldsteel World scrap consumption [Mt]")
    return (ws_scrap_global,)


@app.cell
def _(pd, ws_digitised_dir):
    # Per-country / per-region scrap consumption from the yearbooks 2000-2008, unit Mt
    def _read_ws_yearbook(year: int) -> pd.DataFrame:
        df = pd.read_excel(
            ws_digitised_dir / "scrap_consumption" / f"scrap_consumption_{year}.xlsx"
        )
        df = df[["country_name", "Consumption"]].rename(
            columns={"country_name": "region", "Consumption": "value"}
        )
        df["region"] = (
            df["region"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
        )
        # unify the varying EU aggregate labels, e.g. "European Union ( 15 )"
        # df["region"] = df["region"].str.replace(
        #    r"^European Union.*$", "European Union", regex=True
        # )
        df["year"] = year
        return df.dropna(subset="value")


    ws_scrap_yearbook = pd.concat(
        [_read_ws_yearbook(y) for y in range(2000, 2009)], ignore_index=True
    ).assign(source="Worldsteel Yearbook")
    ws_scrap_yearbook
    return (ws_scrap_yearbook,)


@app.cell
def _(mo, ws_scrap_yearbook):
    eu_labels = ws_scrap_yearbook.loc[
        ws_scrap_yearbook["region"].str.contains(r"^European Union.*$", regex=True),
        "region",
    ].unique()
    mo.md(
        f"Note: EU aggregate labels found in the yearbooks: `{eu_labels}` (membership differs by year)."
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Worldsteel database
    """)
    return


@app.cell
def _(mo, pd, ws_database_dir):
    def read_ws_database(filename: str) -> pd.DataFrame:
        """Read a Worldsteel database export (kt) into a long frame in Mt.

        Mirrors readWorldSteelDatabase.R: skip the two header rows and drop the five
        trailing copyright/retrieval rows.
        """
        df = pd.read_excel(ws_database_dir / filename, skiprows=2).iloc[:-5]
        return (
            df.rename(columns={"Country": "region"})
            .melt(id_vars="region", var_name="year", value_name="value")
            .astype({"year": int})
            .dropna(subset="value")
            .assign(value=lambda d: d["value"] / 1e3)
            .set_index(["region", "year"])
        )


    ws_crude = read_ws_database("P01_crude_2023-10-23.xlsx")
    ws_crude.query("region == 'World'").sort_values("year").pipe(
        lambda df: mo.ui.table(df, label="Worldsteel World crude steel production [Mt]")
    )
    return read_ws_database, ws_crude


@app.cell
def _(mo, read_ws_database):
    ws_eaf = read_ws_database("P06_eaf_2023-10-23.xlsx")
    mo.ui.table(
        ws_eaf.query("region == 'World'").sort_values("year"),
        label="Worldsteel World EAF crude steel production [Mt]",
    )
    return (ws_eaf,)


@app.cell
def _(mo, read_ws_database):
    ws_bof = read_ws_database("P05_bof_2023-10-23.xlsx")
    mo.ui.table(
        ws_bof.query("region == 'World'").sort_values("year"),
        label="Worldsteel World BOF crude steel production [Mt]",
    )
    return (ws_bof,)


@app.cell
def _(mo, read_ws_database):
    ws_otherproc = read_ws_database("P07_otherproc_2023-10-23.xlsx")
    mo.ui.table(
        ws_otherproc.query("region == 'World'").sort_values("year"),
        label="Worldsteel World other process crude steel production [Mt]",
    )
    return (ws_otherproc,)


@app.cell
def _(pd, px, ws_bof, ws_crude, ws_eaf, ws_otherproc):
    # Worldsteel steel production consistency check: total production vs sum of EAF, BOF and other processes.
    ws_by_type = pd.concat(
        [
            ws_eaf.assign(type="EAF"),
            ws_bof.assign(type="BOF"),
            ws_otherproc.assign(type="Other process"),
        ],
    )
    ws_by_type = ws_by_type.groupby(["region", "year"]).agg(total_by_type=("value", "sum"))
    ws_by_type_comparison = ws_crude.join(
        ws_by_type,
        how="outer",
    )
    ws_by_type_comparison_world = ws_by_type_comparison.query("region == 'World'")
    px.line(
        ws_by_type_comparison_world,
        x=ws_by_type_comparison_world.index.get_level_values("year"),
        y=["value", "total_by_type"],
        markers=True,
        title="Worldsteel World crude steel production by process type [Mt]",
    ).show()
    return (ws_by_type_comparison,)


@app.cell
def _(px, ws_by_type_comparison):
    ws_by_type_gap = ws_by_type_comparison.assign(
        gap=lambda df: df["value"] - df["total_by_type"],
        gap_percent=lambda df: (
            abs((df["value"] - df["total_by_type"]))
            / df["value"].where(df["value"] != 0)
            * 100
        ),
    ).where(lambda df: df["gap_percent"] > 0.05)
    px.histogram(
        ws_by_type_gap,
        x="gap_percent",
        color=ws_by_type_gap.index.get_level_values("region"),
        hover_data=[
            ws_by_type_gap.index.get_level_values("region"),
            "value",
            "total_by_type",
        ],
        labels="region",
        title="Worldsteel World crude steel production gap by process type [%]",
    ).show()
    return (ws_by_type_gap,)


@app.cell
def _(mo, ws_by_type_gap):
    ws_by_type_gap.sort_values("gap_percent", ascending=False).pipe(
        lambda df: mo.ui.table(
            df, label="Worldsteel World crude steel production gap by process type [%]"
        )
    )
    return


@app.cell
def _(mo, read_ws_database):
    ws_pigiron_import = read_ws_database("T12_imports_pigiron-2023-10-23.xlsx").rename(
        columns={"value": "pigiron_import"}
    )
    ws_pigiron_export = read_ws_database("T11_exports_pigiron-2023-10-23.xlsx").rename(
        columns={"value": "pigiron_export"}
    )
    ws_pigiron_trade = (
        ws_pigiron_import.merge(
            ws_pigiron_export,
            on=["region", "year"],
            how="outer",
        )
        .assign(pigiron_trade_net=lambda df: df["pigiron_import"] - df["pigiron_export"])
        .sort_values(["region", "year"])
    )
    mo.ui.table(
        ws_pigiron_trade.query("region == 'World'").sort_values("year")[
            ["pigiron_import", "pigiron_export", "pigiron_trade_net"]
        ],
        label="Worldsteel World pig iron trade [Mt]",
    )
    return (ws_pigiron_trade,)


@app.cell
def _(mo, ws_pigiron_trade):
    # According to Metalloinvest p.157: Outside of China and India, the largest sources of steelmaking demand for merchant pig iron are in the U.S.,
    # Japan, Brazil, Italy and South Korea. The U.S. has led the way in terms of EAF-based flat rolled steel. In Europe,
    # there is a single producer each in Italy and Spain, though the latter is not currently operating at full capacity
    # The following table shows that this is indeed the case except:
    # - India and Brazil have a low pig iron import in Worldsteel data, but are exporters
    # - Türkiye, Taiwan, Germany and Thailand also have a sizable pig iron import in Worldsteel data
    ws_pigiron_trade_totals = (
        ws_pigiron_trade.groupby("region")
        .agg(
            pigiron_import_total=("pigiron_import", "sum"),
            pigiron_export_total=("pigiron_export", "sum"),
            pigiron_trade_net_total=("pigiron_trade_net", "sum"),
        )
        .sort_values("pigiron_import_total", ascending=False)
    )
    mo.ui.table(
        ws_pigiron_trade_totals, label="Worldsteel World pig iron trade totals [Mt]"
    )
    return (ws_pigiron_trade_totals,)


@app.cell
def _(px, ws_pigiron_trade, ws_pigiron_trade_totals):
    # According to Metalloinvest p.157: demand for merchant pig iron has declined over recent years in most of the major markets
    # That doesn't seem to be really the case in Worldsteel data - seems to be rather constant
    top_regions = (
        ws_pigiron_trade_totals.query("pigiron_import_total > 0").head(10).index.tolist()
    )
    trade_top_regions = ws_pigiron_trade.query("region in @top_regions & region != 'World'")
    px.line(
        trade_top_regions,
        x=trade_top_regions.index.get_level_values("year"),
        color=trade_top_regions.index.get_level_values("region"),
        y="pigiron_import",
        markers=True,
        title="Worldsteel pig iron trade in major markets [Mt]",
    ).show()
    return


@app.cell
def _(mo, read_ws_database, ws_pigiron_trade):
    ws_pigiron = read_ws_database("P26_pigiron_2023-10-23.xlsx").rename(
        columns={"value": "pigiron"}
    )
    ws_dri = read_ws_database("P27_driron_2023-10-23.xlsx").rename(columns={"value": "dri"})
    ws_iron = ws_pigiron.join([ws_pigiron_trade, ws_dri], how="outer").assign(
        total_iron=lambda df: df["pigiron"] + df["dri"],
        pigiron_after_export=lambda df: df["pigiron"] - df["pigiron_export"],
        pigiron_after_import=lambda df: df["pigiron"] + df["pigiron_import"],
    )
    mo.ui.table(
        ws_iron.query("region != 'World'"), label="Worldsteel World iron production [Mt]"
    )
    return (ws_iron,)


@app.cell
def _(ws_bof, ws_eaf, ws_iron):
    # According to JRC69967 Table 7.3, in 1t of BOF crude steel products (after casting and other losses), 788 – 931kg of pig iron is used, so let's take the average of 860kg
    # According to Metalloinvest p.156, merchandised pig iron is either used in EAF steelmaking (flat-rolled) or for foundries producing grey or ductile iron castings.
    # so we don't expect traded pig iron to be used in BOF steelmaking.
    ws_bof_consistency = (
        ws_iron.join(
            [
                ws_bof.rename(columns={"value": "bof"}),
                ws_eaf.rename(columns={"value": "eaf"}),
            ],
            how="outer",
        )
        .assign(
            bof_share=lambda df: (
                df["bof"] / (df["bof"] + df["eaf"]).where((df["bof"] + df["eaf"]) != 0)
            ),
            eaf_share=lambda df: (
                df["eaf"] / (df["bof"] + df["eaf"]).where((df["bof"] + df["eaf"]) != 0)
            ),
            pigiron_bof_rate_raw=lambda df: df["pigiron"] / df["bof"].where(df["bof"] != 0),
            pigiron_bof_rate=lambda df: (
                df["pigiron_after_export"] / df["bof"].where(df["bof"] != 0)
            ),
            bof_gap_raw=lambda df: df["pigiron"] - 0.86 * df["bof"],
            bof_gap=lambda df: df["pigiron_after_export"] - 0.86 * df["bof"],
            bof_gap_percent=lambda df: (
                (df["bof_gap"] / df["bof"].where(df["bof"] != 0)) * 100
            ),
        )
        .sort_values(["region", "year"])
        .query("region != 'Others'")
    )
    ws_bof_consistency
    return (ws_bof_consistency,)


@app.cell
def _(px, ws_bof_consistency):
    px.scatter(
        ws_bof_consistency,
        x=ws_bof_consistency.index.get_level_values("year"),
        y="pigiron_bof_rate",
        color=ws_bof_consistency.index.get_level_values("region"),
        hover_data=[
            ws_bof_consistency.index.get_level_values("region"),
            "pigiron",
            "bof",
            "pigiron_after_export",
        ],
        labels="region",
        title="Worldsteel World pig iron share in BOF crude steel production",
    ).show()
    return


@app.cell
def _(mo, ws_bof_consistency):
    region_dropdown = mo.ui.dropdown(
        ws_bof_consistency.index.get_level_values("region").unique().tolist(),
        label="Select region",
        value="World",
    )
    region_dropdown
    return (region_dropdown,)


@app.cell
def _(px, region_dropdown, ws_bof_consistency):
    region = region_dropdown.value
    _data = ws_bof_consistency.query("region == @region")
    px.scatter(
        _data,
        x=_data.index.get_level_values("year"),
        y="pigiron_bof_rate",
        color=_data.index.get_level_values("region"),
        hover_data=[
            _data.index.get_level_values("region"),
            "pigiron",
            "bof",
            "pigiron_after_export",
        ],
        labels="region",
        title=f"Worldsteel pig iron share in BOF crude steel production for region {region}",
    ).show()
    return


@app.cell
def _(px, ws_bof_consistency):
    histo = px.histogram(
        ws_bof_consistency,
        x="pigiron_bof_rate",
        color=ws_bof_consistency.index.get_level_values("region"),
        hover_data=[ws_bof_consistency.index.get_level_values("region"), "pigiron", "bof"],
        labels="region",
        title="Worldsteel pig iron rate in BOF crude steel production",
    )
    histo.add_vrect(
        x0=0.788,
        x1=0.931,
        fillcolor="green",
        opacity=0.2,
        layer="below",
        line_width=0,
        annotation_text="EU JRC 69967",
        annotation_position="top left",
    )
    histo.show()
    return


@app.cell
def _(mo, ws_bof_consistency):
    mo.md(
        f"Worldsteel pig iron rate in BOF crude steel production: \n - reported: {ws_bof_consistency['pigiron_bof_rate'].mean():.2%} ± {ws_bof_consistency['pigiron_bof_rate'].std():.2%} \n - raw: {ws_bof_consistency['pigiron_bof_rate_raw'].mean():.2%} ± {ws_bof_consistency['pigiron_bof_rate_raw'].std():.2%}"
    )
    return


@app.cell
def _(px, ws_bof_consistency):
    _data = ws_bof_consistency.query("region != 'World'")
    px.scatter(
        _data,
        x="eaf_share",
        y="pigiron_bof_rate",
        color=_data.index.get_level_values("region"),
        hover_data=[
            _data.index.get_level_values("region"),
            _data.index.get_level_values("year"),
            "pigiron",
            "bof",
            "pigiron_after_export",
            "pigiron_bof_rate",
            "pigiron_bof_rate_raw",
        ],
        labels="region",
        title="Worldsteel pig iron/bof vs EAF share",
    ).show()
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Would have expected that the higher the EAF production is the lower the pig iron rate in BOF crude steel production is, but the correlation is not very strong (-0.25). Reason for my expectation is that some pig iron is used in EAF production, so the more EAF production there is, the less overall pig iron is used in BOF production.
    """)
    return


@app.cell
def _(ws_bof_consistency):
    # calculate correlation between EAF share and pig iron rate in BOF crude steel production
    corr = ws_bof_consistency.corr()
    corr
    return


@app.cell
def _(px, ws_bof_consistency):
    px.scatter(
        ws_bof_consistency,
        x=ws_bof_consistency.index.get_level_values("year"),
        y="bof_gap",
        color=ws_bof_consistency.index.get_level_values("region"),
        hover_data=[ws_bof_consistency.index.get_level_values("region"), "pigiron", "bof"],
        labels="region",
        title="Worldsteel pig iron gap in BOF crude steel production (assuming 86% pig iron content in BOF steel)",
    ).show()
    return


@app.cell
def _(px, ws_bof_consistency):
    px.histogram(
        ws_bof_consistency,
        x="bof_gap_percent",
        color=ws_bof_consistency.index.get_level_values("region"),
        hover_data=[ws_bof_consistency.index.get_level_values("region"), "pigiron", "bof"],
        labels="region",
        title="Worldsteel World pig iron gap in BOF crude steel production",
    ).show()
    return


@app.cell
def _(ws_bof_consistency):
    # For one region:
    ws_bof_consistency_region = ws_bof_consistency.xs("Italy", level="region")
    ws_bof_consistency_region
    return


@app.cell
def _(mo, ws_bof_consistency):
    # According to JRC69967 Table 7.3, in 1t of BOF crude steel products (after casting and other losses ??):
    #    - 788-931kg of pig iron is used (average 860kg)
    #    - 101-340kg of scrap is used (average 220kg)
    # According to JRC69967 Table 8.1, in 1t of EAF liquid steel (after casting and other losses ??):
    #    - 0-153kg of pig iron (average 76.5kg)
    #    - 1039-1232kg of scrap (average 1135.5kg)
    #    - 0-215kg of DRI (average 107.5kg)
    #    By far the main iron source for an EAF is scrap. Hot metal and DRI are used by a rather small number of operators, generally in a rather sporadic fashion. Thus, it is difficult to indicate
    #    representative range.
    # According to https://transitionasia.org/wp-content/uploads/2023/02/TA-Steel-Explainer2023-1.pdf,
    #     - EAFs in China use about 50% pig iron
    # According to https://www.majesticsteel.com/pig-iron/
    #     - EAFs (in the US?) use about 15% pig iron

    ws_iron_demand = ws_bof_consistency.assign(
        pigiron_demand=lambda df: 0.86 * df["bof"] + 0.0765 * df["eaf"],
        scrap_demand=lambda df: 0.22 * df["bof"] + 1.1355 * df["eaf"],
        naive_scrap_demand=lambda df: df["eaf"] - df["dri"],
        dri_demand=lambda df: 0.1075 * df["eaf"],
        pigiron_gap=lambda df: (
            df["pigiron"] - df["pigiron_demand"] + df["pigiron_trade_net"]
        ),
        pigiron_gap_percent=lambda df: (
            (df["pigiron_gap"] / df["bof"].where(df["bof"] != 0)) * 100
        ),
        # scrap_gap=lambda df: df["scrap"] - df["scrap_demand"],
        # scrap_gap_percent=lambda df: (
        #    (df["scrap_gap"] / df["scrap"].where(df["scrap"] != 0)) * 100
        # ),
        dri_gap=lambda df: df["dri"] - df["dri_demand"],
        dri_gap_percent=lambda df: (df["dri_gap"] / df["dri"].where(df["dri"] != 0)) * 100,
    )
    mo.ui.table(
        ws_iron_demand.query("region == 'World'"),
        label="Worldsteel world iron demand vs production [Mt]",
    )
    return (ws_iron_demand,)


@app.cell
def _(px, ws_iron_demand):
    px.histogram(
        ws_iron_demand,
        x="pigiron_gap_percent",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[ws_iron_demand.index.get_level_values("region"), "pigiron", "bof"],
        labels="region",
        title="Worldsteel World pig iron gap in BOF crude steel production vs demand",
    ).show()
    return


@app.cell
def _(mo, ws_iron_demand):
    # Statistics on the pig iron gap in BOF crude steel production vs demand
    _data = ws_iron_demand["pigiron_gap_percent"]
    mo.md(
        f"Worldsteel pig iron gap in BOF crude steel production vs demand: \n - mean: {_data.mean():.2%} ± {_data.std():.2%} \n - median: {_data.median():.2%} \n - min: {_data.min():.2%} \n - max: {_data.max():.2%}"
    )
    return


@app.cell
def _(px, ws_iron_demand):
    px.histogram(
        ws_iron_demand,
        x="dri_gap_percent",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[ws_iron_demand.index.get_level_values("region"), "dri", "eaf"],
        labels="region",
        title="Worldsteel World DRI gap in EAF crude steel production vs demand",
    ).show()
    return


@app.cell
def _(px, ws_iron_demand):
    px.scatter(
        ws_iron_demand,
        x="scrap_demand",
        y="naive_scrap_demand",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[
            ws_iron_demand.index.get_level_values("region"),
            "scrap_demand",
            "naive_scrap_demand",
        ],
        labels="region",
        title="Worldsteel World scrap demand in EAF crude steel production vs naive demand",
    ).show()
    return


@app.cell
def _(px, ws_iron_demand):
    px.scatter(
        ws_iron_demand,
        x="bof",
        y="pigiron",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[
            ws_iron_demand.index.get_level_values("region"),
            "bof",
            "pigiron",
        ],
        labels="region",
        title="Worldsteel World pig iron vs BOF crude steel production",
    ).show()
    return


@app.cell
def _(px, ws_iron_demand):
    _scatter = px.scatter(
        ws_iron_demand,
        x="bof",
        y="pigiron_after_export",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[
            ws_iron_demand.index.get_level_values("region"),
            ws_iron_demand.index.get_level_values("year"),
            "bof",
            "pigiron",
            "pigiron_after_export",
        ],
        labels="region",
        title="Worldsteel World pig iron vs BOF crude steel production",
    )
    _scatter.add_shape(
        type="line",
        x0=ws_iron_demand["bof"].min(),
        x1=ws_iron_demand["bof"].max(),
        y0=0.86 * ws_iron_demand["bof"].min(),
        y1=0.86 * ws_iron_demand["bof"].max(),
        line={"color": "red", "dash": "dash"},
        name="Expected pig iron demand in BOF crude steel production (0.86 * BOF)",
    )

    _scatter.show()
    return


@app.cell
def _(px, ws_iron_demand):
    px.scatter(
        ws_iron_demand,
        x="eaf",
        y="dri",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[
            ws_iron_demand.index.get_level_values("region"),
            ws_iron_demand.index.get_level_values("year"),
            "eaf",
            "dri",
        ],
        labels="region",
        title="Worldsteel World DRI vs EAF crude steel production",
    ).show()
    return


@app.cell
def _(px, ws_iron_demand):
    _scatter = px.scatter(
        ws_iron_demand,
        x="eaf",
        y="naive_scrap_demand",
        color=ws_iron_demand.index.get_level_values("region"),
        hover_data=[
            ws_iron_demand.index.get_level_values("region"),
            ws_iron_demand.index.get_level_values("year"),
            "eaf",
            "dri",
            "dri_demand",
            "naive_scrap_demand",
        ],
        labels="region",
        title="Worldsteel EAF crude steel production vs naive scrap demand (EAF - DRI)",
    )
    _scatter.add_shape(
        type="line",
        x0=ws_iron_demand["eaf"].min(),
        x1=ws_iron_demand["eaf"].max(),
        y0=1.1355 * ws_iron_demand["eaf"].min(),
        y1=1.1355 * ws_iron_demand["eaf"].max(),
        line=dict(color="red", dash="dash"),
        name="Expected scrap demand in EAF crude steel production (1.1355 * EAF)",
    )
    _scatter.show()
    return


@app.cell
def _(mo):
    mo.md("""
    ## Region mapping

    BIR reports a handful of large regions. `ws_yearbook_region` is the matching row in
    the yearbook tables, `ws_database_countries` the countries summed from the online
    database. Regions without a yearbook counterpart (India, Iran) are contained in
    Worldsteel's "Other Asia"/"Middle East" residuals and can only be compared through
    production-based shares.
    """)
    return


@app.cell
def _():
    eu28_countries = [
        "Austria",
        "Belgium",
        "Bulgaria",
        "Croatia",
        "Cyprus",
        "Czechia",
        "Denmark",
        "Estonia",
        "Finland",
        "France",
        "Germany",
        "Greece",
        "Hungary",
        "Ireland",
        "Italy",
        "Latvia",
        "Lithuania",
        "Luxembourg",
        "Malta",
        "Netherlands",
        "Poland",
        "Portugal",
        "Romania",
        "Slovakia",
        "Slovenia",
        "Spain",
        "Sweden",
        "United Kingdom",
    ]

    region_map = {
        "World": {"ws_yearbook_region": "World", "ws_database_countries": ["World"]},
        "China": {"ws_yearbook_region": "China", "ws_database_countries": ["China"]},
        "EU 28": {
            "ws_yearbook_region": "European Union",
            "ws_database_countries": eu28_countries,
        },
        "USA": {
            "ws_yearbook_region": "United States",
            "ws_database_countries": ["United States"],
        },
        "Japan": {"ws_yearbook_region": "Japan", "ws_database_countries": ["Japan"]},
        "Turkey": {
            "ws_yearbook_region": "Turkey",
            "ws_database_countries": ["Türkiye"],
        },
        "Korea": {
            "ws_yearbook_region": "South Korea",
            "ws_database_countries": ["South Korea"],
        },
        "Canada": {
            "ws_yearbook_region": "Canada",
            "ws_database_countries": ["Canada"],
        },
        # BIR reports Russia, the yearbooks only the CIS aggregate (incl. Ukraine etc.)
        "Russia": {"ws_yearbook_region": "CIS", "ws_database_countries": ["Russia"]},
        "India": {"ws_yearbook_region": None, "ws_database_countries": ["India"]},
        "Iran": {"ws_yearbook_region": None, "ws_database_countries": ["Iran"]},
    }
    return (region_map,)


@app.cell
def _(mo, region_map, ws_crude):
    _ws_countries = set(ws_crude.index.get_level_values("region"))
    missing_countries = {
        region: sorted(set(spec["ws_database_countries"] or []) - _ws_countries)
        for region, spec in region_map.items()
    }
    missing_countries = {k: v for k, v in missing_countries.items() if v}
    mo.md(f"Countries not present in the Worldsteel database: `{missing_countries}`")
    return


@app.cell
def _(pd, region_map, ws_bof, ws_crude, ws_eaf):
    def aggregate_ws_database(df: pd.DataFrame) -> pd.DataFrame:
        """Sum a Worldsteel database frame to the BIR regions."""
        frames = []
        for region, spec in region_map.items():
            countries = spec["ws_database_countries"]
            subset = df.loc[df.index.get_level_values("region").isin(countries)]
            if subset.empty:
                continue
            frames.append(
                subset.groupby("year")["value"].sum().reset_index().assign(region=region)
            )
        return pd.concat(frames, ignore_index=True)


    ws_crude_regional = aggregate_ws_database(ws_crude)
    ws_eaf_regional = aggregate_ws_database(ws_eaf)
    ws_bof_regional = aggregate_ws_database(ws_bof)
    return ws_crude_regional, ws_eaf_regional


@app.cell
def _(pd, region_map, ws_scrap_yearbook):
    _yearbook_rows = []
    for _region, _spec in region_map.items():
        _ws_region = _spec["ws_yearbook_region"]
        if _ws_region is None:
            continue
        _subset = ws_scrap_yearbook[ws_scrap_yearbook["region"] == _ws_region]
        if _subset.empty:
            continue
        _yearbook_rows.append(_subset.assign(region=_region))
    ws_scrap_regional = pd.concat(_yearbook_rows, ignore_index=True)
    ws_scrap_regional
    return (ws_scrap_regional,)


@app.cell
def _(mo):
    mo.md("""
    ## Global scrap consumption
    """)
    return


@app.cell
def _(bir_consumption, pd, px, ws_scrap_global, ws_scrap_regional):
    scrap_global_comparison = pd.concat(
        [
            bir_consumption.query("region == 'World'"),
            ws_scrap_regional.query("region == 'World'"),
            ws_scrap_global.reset_index(),
        ],
        ignore_index=True,
    ).sort_values("year")

    px.line(
        scrap_global_comparison,
        x="year",
        y="value",
        color="source",
        markers=True,
        title="Global steel scrap consumption",
        labels={"value": "Scrap consumption [Mt]", "year": "Year"},
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Regional scrap consumption
    """)
    return


@app.cell
def _(bir_consumption, mo, ws_scrap_regional):
    comparable_regions = sorted(
        set(bir_consumption.index.get_level_values("region"))
        & set(ws_scrap_regional["region"])
    )
    consumption_region_picker = mo.ui.dropdown(
        options=comparable_regions,
        value="World" if "World" in comparable_regions else comparable_regions[0],
        label="Region",
    )
    consumption_region_picker
    return (consumption_region_picker,)


@app.cell
def _(
    bir_consumption,
    consumption_region_picker,
    pd,
    px,
    region_map,
    ws_scrap_regional,
):
    _region = consumption_region_picker.value
    consumption_comparison = (
        pd.concat(
            [
                bir_consumption.xs(_region, level="region").assign(source="BIR"),
                ws_scrap_regional[ws_scrap_regional["region"] == _region]
                .set_index("year")
                .assign(source="Worldsteel"),
            ],
        )
        .sort_values("year")
        .pivot_table(index="year", columns="source", values="value")
    )

    px.line(
        consumption_comparison.reset_index(),
        x="year",
        y=[c for c in ("BIR", "Worldsteel") if c in consumption_comparison],
        markers=True,
        title=(
            f"Steel scrap consumption, BIR '{_region}' vs. Worldsteel yearbook "
            f"'{region_map[_region]['ws_yearbook_region']}'"
        ),
        labels={
            "value": "Scrap consumption [Mt]",
            "year": "Year",
            "variable": "Source",
        },
    )
    return (consumption_comparison,)


@app.cell
def _(consumption_comparison, mo):
    _overlap = consumption_comparison.dropna()
    _overlap = _overlap.assign(
        deviation=lambda d: d["BIR"] - d["Worldsteel"],
        relative_deviation_percent=lambda d: (
            (d["BIR"] - d["Worldsteel"]) / d["Worldsteel"] * 100
        ),
    )
    mo.ui.table(
        _overlap.reset_index(),
        label="Deviation between BIR and Worldsteel scrap consumption [Mt] for selected region",
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## End-of-life scrap availability

    Worldsteel estimates the end-of-life scrap availability 1990-2050 for four regions
    (China, EU+NAFTA+Japan, Other Asia, RoW) and the prompt scrap availability for the
    world as a whole. Neither includes home scrap, so both are expected to stay below
    total scrap consumption. The series are compared with scrap consumption summed to
    the same regions:

    - `World`: sum of the four end-of-life regions, with and without prompt scrap, vs.
      BIR World and the Worldsteel global series 1975-2008.
    - `China`: directly comparable in all sources.
    - `EU+NAFTA+Japan`: BIR has no Mexico and Canada only for 2017-2019, so the BIR
      aggregate covers EU 28, USA and Japan only. The yearbooks report the EU 15 until
      2005, so only the EU 27 years 2006-2008 are used.
    """)
    return


@app.cell
def _(mo, pd, ws_parameters_dir):
    # Worldsteel end-of-life (per region) and prompt (global) scrap availability
    # 1990-2050, unit Mt
    ws_scrap_availability = (
        pd.read_csv(
            ws_parameters_dir / "scrap_availability.csv",
            skipinitialspace=True,
            quotechar="'",
        )
        .melt(id_vars="variable", var_name="year", value_name="value")
        .astype({"year": int})
        .assign(
            scrap_type=lambda df: df["variable"].str.split(": ").str[0],
            # the prompt scrap row has no region suffix
            region=lambda df: df["variable"].str.split(": ").str[1].fillna("World"),
        )
        .set_index(["scrap_type", "region", "year"])
    )
    mo.ui.table(ws_scrap_availability, label="Worldsteel scrap availability [Mt]")
    return (ws_scrap_availability,)


@app.cell
def _(px, ws_scrap_availability):
    px.area(
        ws_scrap_availability.reset_index(),
        x="year",
        y="value",
        color="variable",
        title="Worldsteel end-of-life and prompt scrap availability",
        labels={"value": "Scrap [Mt]", "year": "Year", "variable": "Series"},
    )
    return


@app.cell
def _(
    bir_consumption,
    pd,
    ws_scrap_availability,
    ws_scrap_global,
    ws_scrap_yearbook,
):
    _eol_regions = ["China", "EU+NAFTA+Japan", "Other Asia", "RoW"]
    _availability_region_map = {
        "World": {
            "Worldsteel EoL scrap availability": _eol_regions,
            # the global prompt scrap row is the region "World"
            "Worldsteel EoL + prompt scrap availability": [*_eol_regions, "World"],
            "BIR consumption": ["World"],
            "Worldsteel consumption": ["World"],
        },
        "China": {
            "Worldsteel EoL scrap availability": ["China"],
            "BIR consumption": ["China"],
            "Worldsteel consumption": ["China"],
        },
        "EU+NAFTA+Japan": {
            "Worldsteel EoL scrap availability": ["EU+NAFTA+Japan"],
            "BIR consumption": ["EU 28", "USA", "Japan"],
            "Worldsteel consumption": ["European Union ( 27 )", "NAFTA", "Japan"],
        },
    }
    _sources = {
        "Worldsteel EoL scrap availability": ws_scrap_availability.xs(
            "End-of-Life scrap", level="scrap_type"
        ).reset_index(),
        "Worldsteel EoL + prompt scrap availability": ws_scrap_availability.reset_index(),
        "BIR consumption": bir_consumption.reset_index(),
        # the global series covers the yearbook World rows and extends back to 1975
        "Worldsteel consumption": pd.concat(
            [
                ws_scrap_global.reset_index(),
                ws_scrap_yearbook.query("region != 'World'"),
            ],
            ignore_index=True,
        ),
    }


    def _sum_regions(df: pd.DataFrame, regions: list[str]) -> pd.Series:
        """Sum regions per year, keeping only years in which all regions are reported."""
        grouped = df[df["region"].isin(regions)].groupby("year")
        complete = grouped["region"].nunique() == len(regions)
        return grouped["value"].sum()[complete]


    scrap_availability_comparison = pd.concat(
        [
            _sum_regions(_sources[series], regions)
            .reset_index()
            .assign(region=region, series=series)
            for region, spec in _availability_region_map.items()
            for series, regions in spec.items()
        ],
        ignore_index=True,
    )
    return (scrap_availability_comparison,)


@app.cell
def _(mo, scrap_availability_comparison):
    availability_region_picker = mo.ui.dropdown(
        options=list(scrap_availability_comparison["region"].unique()),
        value="World",
        label="Region",
    )
    availability_region_picker
    return (availability_region_picker,)


@app.cell
def _(availability_region_picker, px, scrap_availability_comparison):
    _region = availability_region_picker.value
    px.line(
        scrap_availability_comparison[scrap_availability_comparison["region"] == _region],
        x="year",
        y="value",
        color="series",
        markers=True,
        title=f"End-of-life scrap availability vs. scrap consumption, {_region}",
        labels={"value": "Scrap [Mt]", "year": "Year", "series": "Series"},
    )
    return


@app.cell
def _(mo, scrap_availability_comparison):
    _ratios = scrap_availability_comparison.pivot_table(
        index=["region", "year"], columns="series", values="value"
    )
    for _availability, _label in [
        ("Worldsteel EoL scrap availability", "EoL"),
        ("Worldsteel EoL + prompt scrap availability", "EoL + prompt"),
    ]:
        for _consumption in ["BIR consumption", "Worldsteel consumption"]:
            _ratios[f"{_label} / {_consumption} [%]"] = (
                _ratios[_availability] / _ratios[_consumption] * 100
            )
    mo.ui.table(
        _ratios.dropna(subset=["BIR consumption", "Worldsteel consumption"], how="all")
        .round(1)
        .reset_index(),
        label="End-of-life scrap availability relative to scrap consumption",
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Scrap share in crude steel production

    The direct scrap-consumption overlap is limited to 2004-2008. Over the longer BIR
    period the sources can be compared through the scrap share in crude steel
    production:

    - `BIR share`: share as published by BIR.
    - `BIR consumption / Worldsteel production`: BIR scrap consumption divided by
      Worldsteel database crude steel production (consistency check between the two BIR
      sheets and the production statistics).
    - `Worldsteel consumption / production` — yearbook scrap consumption over the same
      production denominator (2004-2008 only).
    - `Worldsteel EAF share` — EAF share of crude steel production, a lower bound proxy
      for scrap use (BOF routes also charge scrap).
    """)
    return


@app.cell
def _(bir_consumption, bir_share, ws_crude_regional):
    _bir_scrap_from_share = bir_share.merge(
        ws_crude_regional.rename(columns={"value": "production"}).set_index(
            ["region", "year"]
        ),
        left_index=True,
        right_index=True,
    ).assign(scrap_from_share=lambda d: d["value"] / 100 * d["production"])

    bir_scrap = (
        bir_consumption.rename(columns={"value": "scrap_from_consumption"})
        .merge(_bir_scrap_from_share, right_index=True, left_index=True, how="outer")
        .assign(
            scrap=lambda d: d[["scrap_from_consumption", "scrap_from_share"]].mean(axis=1)
        )[["scrap_from_consumption", "scrap_from_share", "scrap"]]
    )
    bir_scrap
    return (bir_scrap,)


@app.cell
def _(
    bir_consumption,
    bir_scrap,
    bir_share,
    pd,
    ws_crude_regional,
    ws_eaf_regional,
    ws_scrap_regional,
):
    _production = ws_crude_regional.rename(columns={"value": "production"}).set_index(
        ["region", "year"]
    )

    _bir_scrap_share = bir_share.assign(
        variable="BIR share",
    )[["value", "variable"]]

    _bir_over_ws = bir_consumption.merge(
        _production, left_index=True, right_index=True
    ).assign(
        value=lambda d: d["value"] / d["production"] * 100,
        variable="BIR consumption / Worldsteel production",
    )[["value", "variable"]]

    _bir_harmon_over_ws = bir_scrap.merge(
        _production, left_index=True, right_index=True
    ).assign(
        value=lambda d: d["scrap"] / d["production"] * 100,
        variable="BIR scrap (combined) / Worldsteel production",
    )[["value", "variable"]]

    _ws_over_ws = (
        ws_scrap_regional.set_index(["region", "year"])
        .merge(_production, left_index=True, right_index=True)
        .assign(
            value=lambda d: d["value"] / d["production"] * 100,
            variable="Worldsteel consumption / production",
        )[["value", "variable"]]
    )

    _eaf = (
        ws_eaf_regional.set_index(["region", "year"])
        .merge(_production, left_index=True, right_index=True)
        .assign(
            value=lambda d: d["value"] / d["production"] * 100,
            variable="Worldsteel EAF share",
        )[["value", "variable"]]
    )

    share_comparison = pd.concat(
        [_bir_scrap_share, _bir_over_ws, _bir_harmon_over_ws, _ws_over_ws, _eaf],
    ).sort_index()
    return (share_comparison,)


@app.cell
def _(mo, share_comparison):
    share_regions = sorted(share_comparison.index.get_level_values("region").unique())
    share_region_picker = mo.ui.dropdown(
        options=share_regions,
        value="World" if "World" in share_regions else share_regions[0],
        label="Region",
    )
    share_region_picker
    return (share_region_picker,)


@app.cell
def _(px, share_comparison, share_region_picker):
    _region = share_region_picker.value
    _data = share_comparison.xs(_region, level="region")
    px.line(
        _data,
        x=_data.index,
        y="value",
        color="variable",
        markers=True,
        title=f"Scrap share in crude steel production, {_region}",
        labels={"value": "Share [%]", "year": "Year", "variable": "Series"},
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    - Difference between BIR reported and BIR consumption / Worldsteel production is due to the fact that BIR's reports slightly different data for the crude steel production denominator in the PDFs (although the source apparently is Worldsteel as well). For example, in 2013: Worldsteel reports 1,653 Mt, BIR reports 1,607 Mt. For a scrap consumption of 580 Mt, this results in a scrap share of 35.1% vs. 36.1%.
    - Difference with Worldsteel consumption / production is due to the fact that the Worldsteel yearbook reports a lower scrap consumption than BIR (e.g. 2006: 459.3 Mt vs. 500 Mt).
    - It's surprising to me that scrap + EAF share actually decreases over time
    """)
    return


@app.cell
def _(mo, share_comparison):
    mo.ui.table(share_comparison, label="Scrap share in crude steel production [%]")
    return


@app.cell
def _(mo):
    mo.md("""
    ## Regional iron-route regression

    Fit a multiple, multi-output linear regression over the overlapping regional-year
    observations. The inputs are BIR scrap consumption and Worldsteel pig iron and DRI
    production; the outputs are Worldsteel BOF and EAF production. The BOF equation is
    constrained to have a zero DRI coefficient, while the EAF equation uses all three
    inputs. The World aggregate is excluded because it duplicates the regional
    observations and would dominate the fit. All quantities are in Mt.
    """)
    return


@app.cell
def _(bir_scrap, pd, region_map, ws_iron_demand):
    _columns = ["pigiron", "dri", "bof", "eaf"]
    _regional_frames = []
    for _region, _spec in region_map.items():
        if _region == "World":
            continue
        _countries = _spec["ws_database_countries"]
        _subset = ws_iron_demand.loc[
            ws_iron_demand.index.get_level_values("region").isin(_countries), _columns
        ]
        if _subset.empty:
            continue
        _regional_frames.append(
            _subset.groupby("year")[_columns]
            .sum(min_count=1)
            .assign(region=_region)
            .reset_index()
        )

    ws_iron_demand_regional = (
        pd.concat(_regional_frames, ignore_index=True)
        .set_index(["region", "year"])
        .sort_index()
    )
    regression_data = (
        bir_scrap[["scrap"]]
        .join(ws_iron_demand_regional, how="inner")
        .apply(pd.to_numeric, errors="coerce")
        .dropna(subset=["scrap", *_columns])
        .sort_index()
    )
    regression_data
    return (regression_data,)


@app.cell
def _(np, pd, regression_data):
    regression_inputs = ["scrap", "pigiron", "dri"]
    regression_outputs = ["bof", "eaf"]

    _x = regression_data[regression_inputs].to_numpy()
    _y = regression_data[regression_outputs].to_numpy()
    _design = np.column_stack([np.ones(len(_x)), _x])
    _bof_design = _design[:, [0, 1, 2]]
    _bof_coefficients, _, _bof_rank, _ = np.linalg.lstsq(_bof_design, _y[:, 0], rcond=None)
    _eaf_coefficients, _, _eaf_rank, _ = np.linalg.lstsq(_design, _y[:, 1], rcond=None)
    _coefficients = np.column_stack([np.append(_bof_coefficients, 0.0), _eaf_coefficients])
    _predicted = _design @ _coefficients

    linear_regression_coefficients = pd.DataFrame(
        _coefficients,
        index=["intercept", *regression_inputs],
        columns=regression_outputs,
    )
    regression_predictions = regression_data[regression_outputs].copy()
    regression_predictions[[f"{output}_predicted" for output in regression_outputs]] = (
        _predicted
    )

    _residuals = _y - _predicted
    _total_sum_squares = ((_y - _y.mean(axis=0)) ** 2).sum(axis=0)
    regression_metrics = pd.DataFrame(
        {
            "r_squared": 1 - (_residuals**2).sum(axis=0) / _total_sum_squares,
            "rmse": np.sqrt((_residuals**2).mean(axis=0)),
            "observations": len(regression_data),
            "design_rank": [_bof_rank, _eaf_rank],
        },
        index=regression_outputs,
    )
    _design
    return (
        linear_regression_coefficients,
        regression_inputs,
        regression_metrics,
        regression_outputs,
        regression_predictions,
    )


@app.cell
def _(linear_regression_coefficients, mo, regression_metrics):
    mo.vstack(
        [
            mo.ui.table(
                linear_regression_coefficients.reset_index(names="term"),
                label="Regression coefficients [Mt output per Mt input]",
            ),
            mo.ui.table(
                regression_metrics.reset_index(names="output"),
                label="In-sample regression metrics",
            ),
        ]
    )
    return


@app.cell
def _(pd, px, regression_predictions):
    _actual = regression_predictions[["bof", "eaf"]].rename(
        columns={"bof": "BOF", "eaf": "EAF"}
    )
    _predicted = regression_predictions[["bof_predicted", "eaf_predicted"]].rename(
        columns={"bof_predicted": "BOF", "eaf_predicted": "EAF"}
    )
    comparison = (
        pd.concat(
            [
                _actual.stack().rename("actual"),
                _predicted.stack().rename("predicted"),
            ],
            axis=1,
        )
        .rename_axis(index=["region", "year", "route"])
        .reset_index()
    )
    _plot = px.scatter(
        comparison,
        x="actual",
        y="predicted",
        color="region",
        facet_col="route",
        hover_data=["region", "year"],
        # trendline="ols",
        title="Regional BOF and EAF production: actual vs regression prediction",
        labels={
            "actual": "Actual production [Mt]",
            "predicted": "Predicted production [Mt]",
        },
    )
    _lower = comparison[["actual", "predicted"]].min().min()
    _upper = comparison[["actual", "predicted"]].max().max()
    _plot.add_shape(
        type="line",
        x0=_lower,
        x1=_upper,
        y0=_lower,
        y1=_upper,
        line=dict(color="red", dash="dash"),
        row="all",
        col="all",
    )
    _plot
    return


@app.cell
def _(mo, pd, regression_data):
    from scipy.optimize import nnls

    _allowed_routes = {
        "scrap": ["bof", "eaf"],
        "pigiron": ["bof", "eaf"],
        "dri": ["eaf"],
    }
    _requirements = pd.DataFrame(
        0.0,
        index=["scrap", "pigiron", "dri"],
        columns=["bof", "eaf"],
    )
    for _input, _routes in _allowed_routes.items():
        _coefficients, _ = nnls(
            regression_data[_routes].to_numpy(),
            regression_data[_input].to_numpy(),
        )
        _requirements.loc[_input, _routes] = _coefficients

    input_requirements = (
        _requirements.T.rename_axis("route")
        .reset_index()
        .assign(route=lambda data: data["route"].str.upper())
    )
    mo.vstack(
        [
            mo.md("""
            ### Inputs needed per 1 Mt of crude steel

            Estimated with a non-negative regression through the origin, with DRI
            restricted to the EAF route. Values are Mt input per Mt crude steel.
            """),
            mo.ui.table(
                input_requirements,
                label="Estimated input required for 1 Mt crude steel production [Mt/Mt]",
            ),
        ]
    )
    return (nnls,)


@app.cell
def _(
    mo,
    nnls,
    np,
    pd,
    regression_data,
    regression_inputs,
    regression_outputs,
):
    _X = regression_data[regression_inputs].to_numpy()
    _Y = regression_data[regression_outputs].to_numpy()

    # Estimate production: solve for A in the equation X * A = Y
    result_lstsq = np.linalg.lstsq(_X, _Y, rcond=None)[0]
    result_nnls = np.vstack([nnls(_X, _Y[:, j])[0] for j in range(_Y.shape[1])]).T
    result_nnls = (
        pd.DataFrame(
            result_nnls,
            index=regression_inputs,
            columns=regression_outputs,
        )
        .reset_index(names="input")
        .rename(columns={"index": "input"})
    )

    # Estimate production requirements for 1t of crude steel: solve for B in the equation Y * B = X
    result_lstsq_inv = np.linalg.lstsq(_Y, _X, rcond=None)[0]
    result_nnls_inv = np.vstack([nnls(_Y, _X[:, j])[0] for j in range(_X.shape[1])]).T

    mo.vstack(
        [
            mo.md("""
            ### Comparison of linear regression and non-negative least squares
            """),
            pd.DataFrame(
                result_lstsq,
                index=regression_inputs,
                columns=regression_outputs,
            )
            .reset_index(names="input")
            .rename(columns={"index": "input"}),
            result_nnls,
            mo.md("""
            ### Comparison of linear regression and non-negative least squares (inverse)
            """),
            pd.DataFrame(
                result_lstsq_inv,
                index=regression_outputs,
                columns=regression_inputs,
            )
            .reset_index(names="output")
            .rename(columns={"index": "output"}),
            pd.DataFrame(
                result_nnls_inv,
                index=regression_outputs,
                columns=regression_inputs,
            )
            .reset_index(names="output")
            .rename(columns={"index": "output"}),
        ]
    )
    return (result_nnls,)


@app.cell
def _(
    mo,
    pd,
    px,
    regression_data,
    regression_inputs,
    regression_outputs,
    result_nnls,
):
    def _add_identity_line(plot, data, *, facets=False):
        _lower = data[["actual", "predicted"]].min().min()
        _upper = data[["actual", "predicted"]].max().max()
        _shape_options = {"row": "all", "col": "all"} if facets else {}
        plot.add_shape(
            type="line",
            x0=_lower,
            x1=_upper,
            y0=_lower,
            y1=_upper,
            line=dict(color="red", dash="dash"),
            **_shape_options,
        )


    _production_nnls = regression_data[regression_inputs].to_numpy() @ result_nnls
    _nnls_predictions = regression_data[regression_outputs].copy()
    _nnls_predictions[[f"{route}_predicted" for route in regression_outputs]] = (
        _production_nnls
    )
    _actual = _nnls_predictions[["bof", "eaf"]].rename(columns={"bof": "BOF", "eaf": "EAF"})
    _predicted = _nnls_predictions[["bof_predicted", "eaf_predicted"]].rename(
        columns={"bof_predicted": "BOF", "eaf_predicted": "EAF"}
    )
    comparison_nnls = (
        pd.concat(
            [
                _actual.stack().rename("actual"),
                _predicted.stack().rename("predicted"),
            ],
            axis=1,
        )
        .rename_axis(index=["region", "year", "route"])
        .reset_index()
    )
    _nnls_plot = px.scatter(
        comparison_nnls,
        x="actual",
        y="predicted",
        color="region",
        facet_col="route",
        hover_data=["region", "year"],
        title="Regional BOF and EAF production: actual vs NNLS prediction",
        labels={
            "actual": "Actual production [Mt]",
            "predicted": "Predicted production [Mt]",
        },
    )
    _add_identity_line(_nnls_plot, comparison_nnls, facets=True)

    comparison_eaf_scrap_dri = (
        regression_data.assign(predicted_naive=lambda df: df["scrap"] + df["dri"])
        .rename(columns={"eaf": "actual"})
        .reset_index()
    )
    _eaf_plot = px.scatter(
        comparison_eaf_scrap_dri,
        x="actual",
        y="predicted_naive",
        color="region",
        hover_data=["region", "year"],
        title="Regional EAF production: actual vs naive prediction from scrap + DRI",
        labels={
            "actual": "Actual EAF production [Mt]",
            "predicted_naive": "Predicted EAF production [Mt]",
        },
    )
    # _add_identity_line(_eaf_plot, comparison_eaf_scrap_dri)

    mo.vstack([_nnls_plot, _eaf_plot])
    return comparison_eaf_scrap_dri, comparison_nnls


@app.cell
def _(comparison_nnls):
    comparison_nnls.query("route == 'EAF'")
    return


@app.cell
def _(comparison_eaf_scrap_dri):
    comparison_eaf_scrap_dri
    return


@app.cell
def _(comparison_eaf_scrap_dri, comparison_nnls, px):
    # Difference between the two methods: NNLS vs naive prediction from scrap + DRI
    comparison_nnls_vs_naive = (
        comparison_nnls.query("route == 'EAF'")[["region", "year", "predicted"]]
        .set_index(["region", "year"])
        .join(
            comparison_eaf_scrap_dri.set_index(["region", "year"]),
            on=["region", "year"],
        )[["predicted", "predicted_naive", "actual"]]
        .assign(diff_predicted=lambda df: df["predicted_naive"] - df["predicted"])
    )
    px.scatter(
        comparison_nnls_vs_naive.reset_index(),
        x="actual",
        y="diff_predicted",
        color=comparison_nnls_vs_naive.reset_index()["region"],
        hover_data=["region", "year"],
        title="Regional EAF production: actual vs (naive prediction from scrap + DRI - NNLS prediction)",
    ).show()
    return (comparison_nnls_vs_naive,)


@app.cell
def _(comparison_nnls_vs_naive, pd):
    # Compare the two methods: NNLS vs naive prediction from scrap + DRI using R-squared
    comparison_nnls_vs_naive_r2 = (
        comparison_nnls_vs_naive.groupby("region")
        .apply(
            lambda df: pd.Series(
                {
                    "r_squared": 1
                    - ((df["actual"] - df["predicted"]) ** 2).sum()
                    / ((df["actual"] - df["actual"].mean()) ** 2).sum(),
                    "r_squared_naive": 1
                    - ((df["actual"] - df["predicted_naive"]) ** 2).sum()
                    / ((df["actual"] - df["actual"].mean()) ** 2).sum(),
                }
            )
        )
        .reset_index()
    )
    comparison_nnls_vs_naive_r2
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Mass-balance equations versus the pooled linear regression

    For each region and year, calculate the following quantities:

    $$L = \frac{P+S+D}{B+E},\quad S_B=LB-P,\quad S_E=LE-D,$$
    $$p_B=S_B/S,\quad p_E=S_E/S=1-p_B,\quad r_B=S_B/B,\quad r_E=S_E/E.$$

    With $P$ = pig iron, $S$ = scrap, $D$ = DRI, $B$ = BOF and $E$ = EAF.
    Moreover, $S_B$ and $S_E$ are the scrap inputs to the BOF and EAF, respectively, and we assume $S_B+S_E=S$ so that first mass-balance equation decomposes into $$ L B = P + S_B,\quad L E = D + S_E. $$
    The factors $p_*$ (called `scrap_part`) represent the share of scrap allocated to each furnace type, and the ratios $r_*$ (called `scrap_rate`) represent the scrap-to-production rates for each furnace type.
    The variable $L$ (called `loss_factor`) represents the overall steel production loss factor, capturing the ratio of total inputs to total outputs.

    Reading these equations backwards, we can estimate the BOF and EAF production from the observed metallic inputs in two ways:

    1. *Fixed scrap part $p_B$*

    For each region, take the arithmetic mean of the annual $L$ and $p_B$ and then estimate the BOF and EAF production using these mean parameters:

    $$\widehat B=(P+\bar p_B S)/\bar L,\qquad
      \widehat E=(D+(1-\bar p_B)S)/\bar L.$$

    Thus the equation coefficients are $1/\bar L$ for BOF pig iron and EAF DRI,
    $\bar p_B/\bar L$ for BOF scrap and $(1-\bar p_B)/\bar L$ for EAF scrap.

    2. *Fixed scrap rate $r_B$*

    Alternatively, take the arithmetic mean $\bar r_B$ of the scrap per tonne of BOF steel $r_B$. With $S_B=\bar r_B \widehat B$, BOF production
    follows from pig iron alone and the EAF takes the rest of the metallic input:

    $$\widehat B=P/(\bar L-\bar r_B),\qquad
      \widehat E=(P+S+D)/\bar L-\widehat B=(D+S-\bar r_B\widehat B)/\bar L,$$

    The equation coefficients are $1/(\bar L-\bar r_B)$ for BOF pig iron, $1/\bar L$ for EAF scrap and DRI,
    and $1/\bar L-1/(\bar L-\bar r_B)=-\bar r_B/(\bar L(\bar L-\bar r_B))$ for EAF pig iron; BOF scrap has none.
    Additional scrap thus goes entirely to the EAF, whereas with a fixed $p_B$ a share $\bar p_B$ of it
    goes to the BOF. The negative EAF pig-iron coefficient is outside what the non-negative pooled
    regression can fit.

    Comparing the mass-balance equation with the pooled regression/NNLS $B=c_B+b_P P+b_S S$ and
    $E=c_E+e_P P+e_S S+e_D D$, the implied parameters are
    $L_B=1/b_P$, $L_E=1/e_D$, $p_B=b_S/b_P$, $p_E=e_S/e_D$.
    The difference is that the regression equations allow two loss factors and need not allocate exactly 100% of scrap.
    Nonzero intercepts and a possible non-zero EAF pig-iron term are additional departures. Note that the scrap rates `r_*` cannot be directly inferred from the regression coefficients, but are calculated from $r_B = S_B/B = p_B S/B$ and $r_E = S_E/E = p_E S/E$ (thus they actually depend on the year + region).

    In the comparison below, undefined ratios are omitted and counted. Negative allocations, shares outside
    [0, 1], and loss factors below 1 are retained and flagged, not clipped.
    All methods use the evaluated years for fitting: the metrics reported below are **in-sample**,
    not an assessment of forecasting performance.
    """)
    return


@app.cell
def _(np, pd):
    def balance_ratio(
        numerator: pd.Series | float,
        denominator: pd.Series | float,
    ) -> pd.Series | float:
        """Divide finite values, returning NaN for undefined ratios."""
        if isinstance(denominator, pd.Series):
            result = numerator / denominator.where(
                np.isfinite(denominator) & denominator.ne(0)
            )
            return result.where(np.isfinite(result))
        if not np.isfinite(denominator) or denominator == 0:
            return numerator * np.nan
        result = numerator / denominator
        if isinstance(result, pd.Series):
            return result.where(np.isfinite(result))
        return float(result) if np.isfinite(result) else np.nan


    def steel_balance_parameters(data: pd.DataFrame) -> pd.DataFrame:
        """Infer annual parameters without clipping inconsistent observations."""
        result = pd.DataFrame(index=data.index)
        result["lossrate"] = balance_ratio(
            data["pigiron"] + data["scrap"] + data["dri"], data["bof"] + data["eaf"]
        )
        for route, primary in [("bof", "pigiron"), ("eaf", "dri")]:
            result[f"{route}scrap"] = result["lossrate"] * data[route] - data[primary]
            result[f"{route}scrap_part"] = balance_ratio(
                result[f"{route}scrap"], data["scrap"]
            )
            result[f"{route}scrap_rate"] = balance_ratio(
                result[f"{route}scrap"], data[route]
            )
        result["parameters_defined"] = np.isfinite(
            result[["lossrate", "bofscrap_part", "eafscrap_part"]]
        ).all(axis=1)
        result["physically_admissible"] = (
            result["parameters_defined"]
            & result["lossrate"].ge(1)
            & result["bofscrap_part"].between(0, 1)
            & result["eafscrap_part"].between(0, 1)
        )
        return result


    def steel_balance_parameters_mean(annual: pd.DataFrame) -> pd.DataFrame:
        """Average annual parameters on a common set of defined years per region.

        The years are those where the parameters of both the fixed scrap share and the fixed BOF
        scrap rate equations are defined, so that both use the same years.
        """
        columns = ["lossrate", "bofscrap_part", "eafscrap_part", "bofscrap_rate"]
        valid = np.isfinite(annual[columns]).all(axis=1)
        result = (
            annual[[*columns, "eafscrap_rate"]].where(valid).groupby(level="region").mean()
        )
        result["years_used"] = valid.groupby(level="region").sum()
        result["years_excluded"] = (
            valid.groupby(level="region").size() - result["years_used"]
        )
        result["invalid_years"] = (
            (valid & ~annual["physically_admissible"]).groupby(level="region").sum()
        )
        result["parameters_defined"] = np.isfinite(result[columns]).all(axis=1)
        result["physically_admissible"] = (
            result["parameters_defined"]
            & result["lossrate"].ge(1)
            & result["bofscrap_part"].between(0, 1)
            & result["eafscrap_part"].between(0, 1)
        )
        result["fixed_rate_admissible"] = (
            result["parameters_defined"]
            & result["lossrate"].ge(1)
            & result["bofscrap_rate"].ge(0)
            & result["lossrate"].gt(result["bofscrap_rate"])
        )
        return result


    def steel_balance_production(
        data: pd.DataFrame, parameters: pd.DataFrame, fixed: str = "bofscrap_part"
    ) -> pd.DataFrame:
        """Predict from inputs and annual or fixed regional parameters only.

        Args:
            data: Inputs ``pigiron``, ``scrap`` and ``dri``.
            parameters: ``lossrate`` and the parameter named by ``fixed`` (with
                ``eafscrap_part`` for ``bofscrap_part``), per region or per region and year.
            fixed: ``bofscrap_part`` holds the share of scrap charged to the BOF fixed,
                ``bofscrap_rate`` the scrap per tonne of BOF steel.

        Returns:
            Predicted ``bof`` and ``eaf`` production.
        """
        if parameters.index.names == ["region"]:
            parameters = parameters.reindex(data.index.get_level_values("region")).set_axis(
                data.index
            )
        else:
            parameters = parameters.reindex(data.index)
        result = pd.DataFrame(index=data.index)
        if fixed == "bofscrap_part":
            result["bof"] = balance_ratio(
                data["pigiron"] + parameters["bofscrap_part"] * data["scrap"],
                parameters["lossrate"],
            )
            result["eaf"] = balance_ratio(
                data["dri"] + parameters["eafscrap_part"] * data["scrap"],
                parameters["lossrate"],
            )
        elif fixed == "bofscrap_rate":
            result["bof"] = balance_ratio(
                data["pigiron"], parameters["lossrate"] - parameters["bofscrap_rate"]
            )
            result["eaf"] = (
                balance_ratio(
                    data["pigiron"] + data["scrap"] + data["dri"], parameters["lossrate"]
                )
                - result["bof"]
            )
        else:
            raise ValueError(f"Unknown fixed parameter {fixed!r}")
        return result


    def steel_equation_coefficients(
        parameters: pd.DataFrame, fixed: str = "bofscrap_part"
    ) -> pd.DataFrame:
        """Translate mass-balance parameters into both routes' linear coefficients.

        Args:
            parameters: Parameters as for `steel_balance_production`.
            fixed: Parameter held fixed, as for `steel_balance_production`.

        Returns:
            Coefficients per route and term, in long format.
        """
        per_input = balance_ratio(1.0, parameters["lossrate"])
        if fixed == "bofscrap_part":
            slopes = {
                "bof": {
                    "pigiron": per_input,
                    "scrap": balance_ratio(
                        parameters["bofscrap_part"], parameters["lossrate"]
                    ),
                },
                "eaf": {
                    "dri": per_input,
                    "scrap": balance_ratio(
                        parameters["eafscrap_part"], parameters["lossrate"]
                    ),
                },
            }
        elif fixed == "bofscrap_rate":
            bof_pigiron = balance_ratio(
                1.0, parameters["lossrate"] - parameters["bofscrap_rate"]
            )
            slopes = {
                "bof": {"pigiron": bof_pigiron},
                "eaf": {
                    "pigiron": per_input - bof_pigiron,
                    "scrap": per_input,
                    "dri": per_input,
                },
            }
        else:
            raise ValueError(f"Unknown fixed parameter {fixed!r}")
        frames = []
        for route, route_slopes in slopes.items():
            frame = pd.DataFrame(
                0.0,
                index=parameters.index,
                columns=["intercept", "pigiron", "scrap", "dri"],
            )
            for term, slope in route_slopes.items():
                frame[term] = slope
            frames.append(
                frame.reset_index()
                .melt(
                    id_vars=list(parameters.index.names),
                    var_name="term",
                    value_name="coefficient",
                )
                .assign(route=route.upper())
            )
        return pd.concat(frames, ignore_index=True)


    def steel_coefficient_parameters(coefficients: pd.DataFrame) -> pd.DataFrame:
        """Interpret regression slopes and expose departures from the equations."""
        rows = []
        for (model, region), group in coefficients.groupby(["model", "region"]):
            terms = group.set_index("term")
            lb = balance_ratio(1.0, terms.loc["pigiron", "bof"])
            le = balance_ratio(1.0, terms.loc["dri", "eaf"])
            pb = balance_ratio(terms.loc["scrap", "bof"], terms.loc["pigiron", "bof"])
            pe = balance_ratio(terms.loc["scrap", "eaf"], terms.loc["dri", "eaf"])
            rows.append(
                {
                    "model": model,
                    "region": region,
                    "lossrate_bof": lb,
                    "lossrate_eaf": le,
                    "bofscrap_part": pb,
                    "eafscrap_part": pe,
                    "scrap_part_sum": pb + pe,
                    "bof_intercept_mt": terms.loc["intercept", "bof"],
                    "eaf_intercept_mt": terms.loc["intercept", "eaf"],
                    "bof_dri_coefficient": terms.loc["dri", "bof"],
                    "eaf_pigiron_coefficient": terms.loc["pigiron", "eaf"],
                    "matches_equations": bool(
                        np.isclose(lb, le)
                        and np.isclose(pb + pe, 1.0)
                        and np.allclose(terms.loc["intercept", ["bof", "eaf"]], 0.0)
                        and np.isclose(terms.loc["dri", "bof"], 0.0)
                        and np.isclose(terms.loc["pigiron", "eaf"], 0.0)
                    ),
                    "physically_admissible": bool(
                        np.isfinite([lb, le, pb, pe]).all()
                        and lb >= 1
                        and le >= 1
                        and 0 <= pb <= 1
                        and 0 <= pe <= 1
                    ),
                }
            )
        return pd.DataFrame(rows)


    def steel_production_metrics(
        predictions: pd.DataFrame, overall: bool = False
    ) -> pd.DataFrame:
        """Score methods on identical finite observations within each route and region."""
        rows = []
        methods = predictions["method"].unique()
        groups = list(predictions.groupby("region"))
        if overall:
            groups = [("All regions (pooled)", predictions), *groups]
        for region, regional in groups:
            for route, group in regional.groupby("route"):
                wide = group.pivot(
                    index=["region", "year"], columns="method", values="predicted"
                ).reindex(columns=methods)
                actual = (
                    group.groupby(["region", "year"])["actual"].first().reindex(wide.index)
                )
                common = np.isfinite(wide).all(axis=1) & np.isfinite(actual)
                observed = actual[common].to_numpy()
                total = ((observed - observed.mean()) ** 2).sum() if len(observed) else 0.0
                for method in methods:
                    error = wide.loc[common, method].to_numpy() - observed
                    rows.append(
                        {
                            "region": region,
                            "route": route,
                            "method": method,
                            "observations": len(error),
                            "excluded": int((~common).sum()),
                            "r_squared": 1 - (error**2).sum() / total
                            if total > 0
                            else np.nan,
                            "rmse": np.sqrt((error**2).mean()) if len(error) else np.nan,
                            "mae": np.abs(error).mean() if len(error) else np.nan,
                            "bias": error.mean() if len(error) else np.nan,
                        }
                    )
        return pd.DataFrame(rows)

    return (
        balance_ratio,
        steel_balance_parameters,
        steel_balance_parameters_mean,
        steel_balance_production,
        steel_coefficient_parameters,
        steel_equation_coefficients,
        steel_production_metrics,
    )


@app.cell
def _(
    balance_ratio,
    pd,
    regression_data,
    result_nnls,
    steel_balance_parameters,
    steel_balance_parameters_mean,
    steel_coefficient_parameters,
):
    balance_parameters = steel_balance_parameters(regression_data)
    balance_parameters_averaged = steel_balance_parameters_mean(balance_parameters)
    pooled = (
        pd.concat(
            [pd.DataFrame({"input": ["intercept"], "bof": 0, "eaf": 0}), result_nnls],
            ignore_index=True,
        )
        .rename(columns={"input": "term"})
        .assign(model="Pooled regression", region="All regions")
    )
    pooled_implied_parameters = steel_coefficient_parameters(
        # linear_regression_coefficients.reset_index(names="term").assign(model="Pooled regression", region="All regions")
        pooled
    )
    pooled_annual_parameters = balance_parameters.iloc[:, :0].copy()
    for _route in ["bof", "eaf"]:
        for _parameter in [f"lossrate_{_route}", f"{_route}scrap_part"]:
            pooled_annual_parameters[_parameter] = pooled_implied_parameters.iloc[0][
                _parameter
            ]
        pooled_annual_parameters[f"{_route}scrap"] = (
            pooled_annual_parameters[f"{_route}scrap_part"] * regression_data["scrap"]
        )
        pooled_annual_parameters[f"{_route}scrap_rate"] = balance_ratio(
            pooled_annual_parameters[f"{_route}scrap"],
            regression_data[f"{_route}"],
        )
    return (
        balance_parameters,
        balance_parameters_averaged,
        pooled,
        pooled_annual_parameters,
        pooled_implied_parameters,
    )


@app.cell
def _(
    balance_parameters,
    balance_parameters_averaged,
    mo,
    pooled_implied_parameters,
):
    mo.vstack(
        [
            mo.ui.table(
                balance_parameters_averaged.reset_index(),
                label="Averaged regional parameters from mass-balance equation",
            ),
            mo.ui.table(
                balance_parameters.reset_index(),
                label="Annual regional parameters from mass-balance equation",
            ),
            mo.ui.table(
                pooled_implied_parameters,
                label="Parameters implied by the pooled regression",
            ),
        ]
    )
    return


@app.cell
def _(
    balance_parameters,
    balance_parameters_averaged,
    pd,
    pooled_annual_parameters,
):
    _annual = balance_parameters.assign(
        lossrate_bof=balance_parameters["lossrate"],
        lossrate_eaf=balance_parameters["lossrate"],
    )
    _columns = [
        "lossrate_bof",
        "lossrate_eaf",
        "bofscrap_part",
        "eafscrap_part",
        "bofscrap_rate",
        "eafscrap_rate",
    ]
    _mean = balance_parameters_averaged.assign(
        lossrate_bof=balance_parameters_averaged["lossrate"],
        lossrate_eaf=balance_parameters_averaged["lossrate"],
    )
    balance_parameter_comparison = pd.concat(
        [
            _annual[_columns].reset_index().assign(method="Mass-balance equations"),
            _mean[_columns]
            .reset_index()
            .assign(method="Mass-balance equations + Region Average"),
            pooled_annual_parameters[_columns]
            .reset_index()
            .assign(method="Pooled regression"),
            pooled_annual_parameters[_columns]
            .groupby(level="region")
            .mean()
            .reset_index()
            .assign(method="Pooled regression (averaged scrap rates)"),
        ],
        ignore_index=True,
    ).melt(id_vars=["region", "year", "method"], var_name="parameter", value_name="value")
    return (balance_parameter_comparison,)


@app.cell
def _(balance_parameter_comparison, mo, px):
    _means = balance_parameter_comparison[balance_parameter_comparison["year"].isna()]
    _annual = balance_parameter_comparison[balance_parameter_comparison["year"].notna()]
    _mean_plot = px.scatter(
        _means,
        x="region",
        y="value",
        color="method",
        symbol="method",
        facet_col="parameter",
        facet_col_wrap=2,
        height=850,
        title="Mass-balance equation parameters versus pooled regression parameters",
        labels={"value": "Parameter [Mt/Mt]"},
    )
    _annual_plot = px.scatter(
        _annual,
        x="region",
        y="value",
        color="method",
        symbol="method",
        facet_col="parameter",
        facet_col_wrap=2,
        hover_data=["year"],
        height=850,
        title="Annual mass-balance equation parameters versus pooled regression parameters",
        labels={"value": "Parameter [Mt/Mt]"},
        opacity=0.6,
    )
    for _plot in [_mean_plot, _annual_plot]:
        _plot.update_yaxes(matches=None)
        _plot.update_layout(legend=dict(orientation="h", y=-0.25))
    mo.vstack([_mean_plot, _annual_plot])
    return


@app.cell
def _(
    balance_parameters,
    balance_parameters_averaged,
    pd,
    pooled,
    steel_equation_coefficients,
):
    _annual = steel_equation_coefficients(balance_parameters).assign(
        method="Mass-balance equations"
    )
    _fixed = steel_equation_coefficients(balance_parameters_averaged).assign(
        method="Mass-balance equations + Region Average (fixed BOF scrap part)"
    )
    _fixed_rate = steel_equation_coefficients(
        balance_parameters_averaged, fixed="bofscrap_rate"
    ).assign(method="Mass-balance equations + Region Average (fixed BOF scrap rate)")
    _pooled = pooled[["term", "bof", "eaf"]].melt(
        id_vars="term", var_name="route", value_name="coefficient"
    )
    _pooled["route"] = _pooled["route"].str.upper()
    _pooled = (
        balance_parameters_averaged.reset_index()[["region"]]
        .merge(_pooled, how="cross")
        .assign(method="Pooled regression")
    )
    balance_coefficient_comparison = pd.concat(
        [_annual, _fixed, _fixed_rate, _pooled], ignore_index=True
    )
    return (balance_coefficient_comparison,)


@app.cell
def _(balance_coefficient_comparison, mo, px):
    _plot = px.scatter(
        balance_coefficient_comparison,
        x="region",
        y="coefficient",
        color="method",
        symbol="method",
        facet_col="term",
        facet_row="route",
        hover_data=["year"],
        title="Linear coefficients",
        height=650,
        opacity=0.65,
        labels={"coefficient": "Slope [Mt/Mt]; intercept [Mt]"},
    )
    _plot.update_yaxes(matches=None)
    _plot.update_layout(legend=dict(orientation="h", y=-0.3))
    mo.vstack(
        [
            _plot,
            mo.ui.table(
                balance_coefficient_comparison, label="Linear coefficient comparison"
            ),
        ]
    )
    return


@app.cell
def _(balance_coefficient_comparison, balance_parameters, mo, px):
    _plot_coeff = px.line(
        balance_coefficient_comparison.loc[
            balance_coefficient_comparison["method"] == "Mass-balance equations"
        ],
        title="Coefficients in mass-balance equation over time",
        x="year",
        y="coefficient",
        color="region",
        line_group="term",
        facet_col="term",
        facet_row="route",
    )
    _plot_coeff.update_yaxes(matches=None)

    # Same for lossrate + scrap part + scrap rate
    _plot_params = px.line(
        balance_parameters.reset_index()[
            [
                "region",
                "year",
                "lossrate",
                "bofscrap_part",
                "eafscrap_part",
                "bofscrap_rate",
                "eafscrap_rate",
            ]
        ].melt(id_vars=["region", "year"]),
        title="Parameters derived from mass-balance over time",
        x="year",
        y="value",
        color="region",
        line_group="variable",
        facet_col="variable",
    )
    _plot_params.update_yaxes(matches=None)
    mo.vstack([_plot_coeff, _plot_params])
    return


@app.cell
def _(
    balance_parameters_averaged,
    pd,
    regression_data,
    regression_predictions,
    steel_balance_production,
    steel_production_metrics,
):
    _inputs = regression_data[["pigiron", "scrap", "dri"]]
    balance_fixed_predictions = steel_balance_production(
        _inputs, balance_parameters_averaged
    )
    balance_fixed_rate_predictions = steel_balance_production(
        _inputs, balance_parameters_averaged, fixed="bofscrap_rate"
    )
    _pooled = regression_predictions[["bof_predicted", "eaf_predicted"]].rename(
        columns={"bof_predicted": "bof", "eaf_predicted": "eaf"}
    )
    _actual = regression_data[["bof", "eaf"]].copy()
    _actual["BOF + EAF"] = _actual["bof"] + _actual["eaf"]
    _frames = []
    for _method, _predictions in [
        (
            "Mass-balance equation + Region average (fixed BOF scrap part)",
            balance_fixed_predictions,
        ),
        (
            "Mass-balance equation + Region average (fixed BOF scrap rate)",
            balance_fixed_rate_predictions,
        ),
        ("Pooled regression", _pooled),
    ]:
        _predictions = _predictions.assign(
            **{"BOF + EAF": _predictions["bof"] + _predictions["eaf"]}
        )
        for _route in ["bof", "eaf", "BOF + EAF"]:
            _frames.append(
                pd.DataFrame(
                    {
                        "actual": _actual[_route],
                        "predicted": _predictions[_route],
                    }
                )
                .reset_index()
                .assign(route=_route.upper(), method=_method)
            )
    balance_production_comparison = pd.concat(_frames, ignore_index=True)
    balance_production_metrics = steel_production_metrics(
        balance_production_comparison, overall=True
    )
    return balance_production_comparison, balance_production_metrics


@app.cell
def _(balance_production_metrics, mo):
    mo.vstack(
        [
            mo.md("""
        ### Production comparison using fixed regional parameters

        Metrics use the same finite region-year observations for all methods,
        separately for BOF, EAF and BOF + EAF. The pooled rows score all observations
        together (they are not averages of regional scores). RMSE, MAE and bias are
        in Mt; positive bias means overprediction. R² is undefined for constant
        observed production. Excluded observation counts are shown explicitly.
        """),
            mo.ui.table(balance_production_metrics, label="In-sample production metrics"),
        ]
    )
    return


@app.cell
def _(balance_production_metrics, mo):
    # Regions where Pooled Regression outperforms Mass-Balance Equations
    _metric_columns = ["r_squared", "rmse", "mae", "bias"]
    _regional = balance_production_metrics.query("region != 'All regions (pooled)'")
    _is_pooled = _regional["method"] == "Pooled regression"
    _fixed = _regional[~_is_pooled][["method", "region", "route", *_metric_columns]]
    _pooled = _regional[_is_pooled][["region", "route", *_metric_columns]]

    pooled_advantage = (
        _fixed.merge(_pooled, on=["region", "route"], suffixes=("_fixed", "_pooled"))
        .set_index(["method", "region", "route"])
    ).assign(
        r_squared_change=lambda d: d["r_squared_pooled"] - d["r_squared_fixed"],
        rmse_reduction=lambda d: d["rmse_fixed"] - d["rmse_pooled"],
        mae_reduction=lambda d: d["mae_fixed"] - d["mae_pooled"],
        absolute_bias_reduction=lambda d: d["bias_fixed"].abs() - d["bias_pooled"].abs(),
        pooled_outperforms=lambda d: d["rmse_reduction"] > 0,
    )

    _winners = pooled_advantage.query("pooled_outperforms").reset_index()
    mo.vstack(
        [
            mo.md(
                "The pooled regression outperforms a variant of the fixed regional "
                "mass-balance equations where its in-sample RMSE is lower."
            ),
            mo.ui.table(
                pooled_advantage.sort_values(
                    "rmse_reduction", ascending=False
                ),  # or: _winners
                label="Region-route combinations where pooled regression has lower RMSE",
            ),
        ]
    )
    return


@app.cell
def _(balance_production_comparison, np, px):
    _plot = px.scatter(
        balance_production_comparison,
        x="actual",
        y="predicted",
        color="method",
        symbol="method",
        facet_col="route",
        hover_data=["region", "year"],
        title="Production: fixed regional equations and pooled regression versus observations",
        labels={
            "actual": "Observed production [Mt]",
            "predicted": "Predicted production [Mt]",
        },
    )
    _values = balance_production_comparison[["actual", "predicted"]].to_numpy()
    _finite = _values[np.isfinite(_values)]
    if len(_finite):
        _low, _high = min(0.0, _finite.min()), _finite.max()
        _plot.add_shape(
            type="line",
            x0=_low,
            x1=_high,
            y0=_low,
            y1=_high,
            line=dict(dash="dash", color="gray"),
            row="all",
            col="all",
        )
    _plot
    return


@app.cell
def _(balance_production_comparison, mo):
    balance_region_picker = mo.ui.dropdown(
        sorted(balance_production_comparison["region"].unique()),
        value=sorted(balance_production_comparison["region"].unique())[0],
        label="Production comparison region",
    )
    balance_region_picker
    return (balance_region_picker,)


@app.cell
def _(balance_production_comparison, balance_region_picker, mo, pd, px):
    _selected = balance_production_comparison[
        balance_production_comparison["region"] == balance_region_picker.value
    ]
    _observed = (
        _selected.drop_duplicates(["year", "route"])[["year", "route", "actual"]]
        .rename(columns={"actual": "production"})
        .assign(method="Observed")
    )
    _series = pd.concat(
        [
            _observed,
            _selected[["year", "route", "method", "predicted"]].rename(
                columns={"predicted": "production"}
            ),
        ],
        ignore_index=True,
    ).sort_values("year")
    _plot = px.line(
        _series,
        x="year",
        y="production",
        color="method",
        line_dash="method",
        facet_col="route",
        markers=True,
        title=f"Observed and reconstructed production: {balance_region_picker.value}",
        labels={"production": "Production [Mt]"},
    )
    _plot.update_yaxes(matches=None)
    mo.vstack([_plot, mo.ui.table(_selected, label="Production comparison by year")])
    return


@app.cell
def _():
    return


@app.cell
def _(mo):
    mo.md("""
    ## Per-region regressions

    Fit the same constrained regression independently for each region. Each BOF model
    uses scrap and pig iron, with its DRI coefficient fixed to zero; each EAF model uses
    scrap, pig iron, and DRI.
    """)
    return


@app.cell
def _(np, pd, regression_data):
    _inputs = ["scrap", "pigiron", "dri"]
    _outputs = ["bof", "eaf"]
    _coefficient_frames = []
    _metric_rows = []
    _prediction_frames = []

    for _region, _data in regression_data.groupby(level="region"):
        _x = _data[_inputs].to_numpy()
        _y = _data[_outputs].to_numpy()
        _design = np.column_stack([np.ones(len(_x)), _x])
        _bof_design = _design[:, [0, 1, 2]]

        _bof_coefficients, _, _bof_rank, _ = np.linalg.lstsq(
            _bof_design, _y[:, 0], rcond=None
        )
        _eaf_coefficients, _, _eaf_rank, _ = np.linalg.lstsq(_design, _y[:, 1], rcond=None)
        _coefficients = np.column_stack(
            [np.append(_bof_coefficients, 0.0), _eaf_coefficients]
        )
        _predicted = _design @ _coefficients
        _residuals = _y - _predicted
        _total_sum_squares = ((_y - _y.mean(axis=0)) ** 2).sum(axis=0)
        _r_squared = np.divide(
            (_total_sum_squares - (_residuals**2).sum(axis=0)),
            _total_sum_squares,
            out=np.full(2, np.nan),
            where=_total_sum_squares != 0,
        )

        _coefficient_frames.append(
            pd.DataFrame(
                _coefficients,
                index=["intercept", *_inputs],
                columns=_outputs,
            )
            .rename_axis("term")
            .reset_index()
            .assign(region=_region)
        )
        for _output_index, _output in enumerate(_outputs):
            _metric_rows.append(
                {
                    "region": _region,
                    "output": _output,
                    "r_squared": _r_squared[_output_index],
                    "rmse": np.sqrt((_residuals[:, _output_index] ** 2).mean()),
                    "observations": len(_data),
                    "design_rank": [_bof_rank, _eaf_rank][_output_index],
                }
            )
        _prediction_frames.append(
            _data[_outputs]
            .assign(
                bof_predicted=_predicted[:, 0],
                eaf_predicted=_predicted[:, 1],
            )
            .reset_index()
        )

    regional_regression_coefficients = pd.concat(_coefficient_frames, ignore_index=True)[
        ["region", "term", *_outputs]
    ]
    regional_regression_metrics = pd.DataFrame(_metric_rows)
    regional_regression_predictions = pd.concat(_prediction_frames, ignore_index=True)
    return (
        regional_regression_coefficients,
        regional_regression_metrics,
        regional_regression_predictions,
    )


@app.cell
def _(px, regional_regression_coefficients):
    _coefficient_data = regional_regression_coefficients[
        regional_regression_coefficients["term"] != "intercept"
    ].melt(
        id_vars=["region", "term"],
        value_vars=["bof", "eaf"],
        var_name="route",
        value_name="coefficient",
    )
    px.scatter(
        _coefficient_data,
        x="region",
        y="coefficient",
        color="term",
        facet_col="route",
        hover_data=["region", "term"],
        title="Regression coefficients by region and production route",
        labels={
            "region": "Region",
            "coefficient": "Regression coefficient [Mt/Mt]",
            "term": "Input",
            "route": "Output",
        },
    )
    return


@app.cell
def _(mo, regional_regression_coefficients):
    _regions = sorted(regional_regression_coefficients["region"].unique())
    regional_regression_picker = mo.ui.dropdown(
        options=_regions,
        value=_regions[0],
        label="Region",
    )
    regional_regression_picker
    return (regional_regression_picker,)


@app.cell
def _(
    mo,
    regional_regression_coefficients,
    regional_regression_metrics,
    regional_regression_picker,
):
    _region = regional_regression_picker.value
    mo.vstack(
        [
            mo.ui.table(
                regional_regression_coefficients[
                    regional_regression_coefficients["region"] == _region
                ],
                label=f"Regression coefficients for {_region}",
            ),
            mo.ui.table(
                regional_regression_metrics[
                    regional_regression_metrics["region"] == _region
                ],
                label=f"In-sample regression metrics for {_region}",
            ),
        ]
    )
    return


@app.cell
def _(pd, px, regional_regression_predictions):
    _actual = (
        regional_regression_predictions.set_index(["region", "year"])[["bof", "eaf"]]
        .rename(columns={"bof": "BOF", "eaf": "EAF"})
        .stack()
        .rename("actual")
    )
    _predicted = (
        regional_regression_predictions.set_index(["region", "year"])[
            ["bof_predicted", "eaf_predicted"]
        ]
        .rename(columns={"bof_predicted": "BOF", "eaf_predicted": "EAF"})
        .stack()
        .rename("predicted")
    )
    _comparison = pd.concat([_actual, _predicted], axis=1).reset_index(
        names=["region", "year", "route"]
    )
    _plot = px.scatter(
        _comparison,
        x="actual",
        y="predicted",
        color="region",
        facet_col="route",
        hover_data=["year"],
        title="Actual vs regression-predicted production",
        labels={
            "actual": "Actual production [Mt]",
            "predicted": "Predicted production [Mt]",
        },
    )
    _plot.update_yaxes(matches=None)
    _plot.update_xaxes(matches=None)
    _plot
    return


if __name__ == "__main__":
    app.run()
