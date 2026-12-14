import marimo

__generated_with = "0.23.16"
app = marimo.App(width="full")


@app.cell
def _():
    # Start as rendered web application:
    # uv run marimo run notebooks/compare_remind_inputs.py
    # Headless, with the data sets as arguments:
    # uv run marimo export html notebooks/compare_remind_inputs.py -o out.html -- \
    #     --old <old .tgz or folder> --new <new .tgz or folder> [--file <file to plot>]
    return


@app.cell
def _():
    from pathlib import Path

    import marimo as mo
    import plotly.express as px

    from remind_mfa.common.madrat_files import (
        REGION_COLUMN,
        VALUE_COLUMN,
        YEAR_COLUMN,
        MadratFiles,
        compare_madrat_files,
        join_values,
        madrat_output_folder,
    )

    return (
        MadratFiles,
        Path,
        REGION_COLUMN,
        VALUE_COLUMN,
        YEAR_COLUMN,
        compare_madrat_files,
        join_values,
        madrat_output_folder,
        mo,
        px,
    )


@app.cell
def _(mo):
    mo.md("""
    # Compare REMIND input data

    Compares the `.cs3r`/`.cs4r` files of two REMIND input data sets, each a `*_remind.tgz` archive
    or a folder, like `madrat::compareData`.
    """)
    return


@app.cell
def _(Path, madrat_output_folder, mo):
    repo_root = next(
        path for path in (Path.cwd(), *Path.cwd().parents) if (path / "pyproject.toml").exists()
    )
    try:
        madrat_output_dir = madrat_output_folder(repo_root)
        candidates = sorted(
            [*madrat_output_dir.glob("*_remind.tgz"), *madrat_output_dir.glob("*_remind")],
            key=lambda path: path.stat().st_mtime,
        )
    except FileNotFoundError:
        madrat_output_dir = None
        candidates = []
    newest_archive = next((str(path) for path in reversed(candidates) if path.suffix == ".tgz"), "")
    cli_args = mo.cli_args()
    old_input = mo.ui.text(
        value=str(cli_args.get("old") or newest_archive),
        label="Old (.tgz or folder)",
        full_width=True,
    )
    new_input = mo.ui.text(
        value=str(cli_args.get("new") or ""),
        label="New (.tgz or folder)",
        full_width=True,
    )
    rtol_input = mo.ui.number(value=1e-6, start=0, step=1e-6, label="Relative tolerance")
    atol_input = mo.ui.number(value=1e-10, start=0, step=1e-10, label="Absolute tolerance")
    mo.vstack(
        [
            old_input,
            new_input,
            mo.hstack([rtol_input, atol_input], justify="start"),
            (
                mo.md(
                    f"Data sets in `{madrat_output_dir}`:\n\n"
                    + "\n".join(f"- `{path}`" for path in reversed(candidates))
                )
                if candidates
                else mo.md(
                    "No `*_remind.tgz` found in the madrat output folder (MADRAT_OUTPUTFOLDER)."
                )
            ),
        ]
    )
    return atol_input, new_input, old_input, rtol_input


@app.cell
def _(MadratFiles, Path, mo, new_input, old_input):
    def _open(text: str, side: str):
        path = Path(text.strip()).expanduser()
        if not text.strip() or not path.exists():
            return None, f"**{side}**: enter the path of an existing `.tgz` archive or folder."
        return MadratFiles(path), None

    old_files, _old_problem = _open(old_input.value, "Old")
    new_files, _new_problem = _open(new_input.value, "New")
    _problems = [problem for problem in (_old_problem, _new_problem) if problem]
    mo.stop(bool(_problems), mo.callout(mo.md("\n\n".join(_problems)), kind="warn"))
    return new_files, old_files


@app.cell
def _(atol_input, compare_madrat_files, mo, new_files, old_files, rtol_input):
    with mo.status.spinner(title="Comparing all files ..."):
        summary = compare_madrat_files(
            old_files, new_files, rtol=rtol_input.value, atol=atol_input.value
        )
    _counts = summary["status"].value_counts()
    mo.vstack(
        [
            mo.md(f"## Summary: `{old_files.label}` → `{new_files.label}`"),
            mo.md(", ".join(f"**{count}** {status}" for status, count in _counts.items())),
            mo.ui.table(summary, page_size=20, selection=None),
        ]
    )
    return (summary,)


@app.cell
def _(mo, summary):
    _common = summary[~summary["status"].isin(["only in old", "only in new"])]["file"].tolist()
    _differing = summary[summary["status"] == "differs"]["file"].tolist()
    _requested = mo.cli_args().get("file")
    _default = next(
        (name for name in (_requested, "f_fedemandInd.cs4r", *_differing) if name in _common),
        _common[0] if _common else None,
    )
    file_picker = mo.ui.dropdown(options=_common, value=_default, label="File", searchable=True)
    file_picker
    return (file_picker,)


@app.cell
def _(file_picker, join_values, mo, new_files, old_files):
    mo.stop(file_picker.value is None, mo.md("No file in both data sets."))
    file_name = file_picker.value
    _old, _new = old_files.read(file_name), new_files.read(file_name)
    mo.stop(
        list(_old.columns) != list(_new.columns),
        mo.callout(
            mo.md(
                f"`{file_name}` has different dimensions: old {list(_old.columns)}, "
                f"new {list(_new.columns)}."
            ),
            kind="warn",
        ),
    )
    joined = join_values(_old, _new)
    return file_name, joined


@app.cell
def _(REGION_COLUMN, VALUE_COLUMN, YEAR_COLUMN, joined, mo):
    def _looks_like_scenarios(values) -> bool:
        return any(str(value).startswith(("SSP", "SDP")) for value in values)

    data_dims = [
        column
        for column in joined.columns
        if column not in (YEAR_COLUMN, REGION_COLUMN, VALUE_COLUMN)
        and column not in ("old", "new", "abs_diff", "rel_diff")
    ]
    _pickers = {}
    for _dim in data_dims:
        _values = sorted(joined[_dim].dropna().unique())
        _scenarios = _looks_like_scenarios(_values)
        _default = ["SSP2"] if _scenarios and "SSP2" in _values else _values[:1]
        _pickers[_dim] = mo.ui.multiselect(
            options=_values,
            value=_default,
            label=f"{_dim} (scenario)" if _scenarios else _dim,
        )
    dim_pickers = mo.ui.dictionary(_pickers)

    _regions = sorted(joined[REGION_COLUMN].unique()) if REGION_COLUMN in joined else []
    region_picker = mo.ui.multiselect(
        options=_regions, value=_regions[:12], label="Regions (one panel each)"
    )
    if YEAR_COLUMN in joined:
        _years = joined[YEAR_COLUMN]
        year_slider = mo.ui.range_slider(
            start=int(_years.min()),
            stop=int(_years.max()),
            value=[int(_years.min()), int(_years.max())],
            step=1,
            label="Years",
            show_value=True,
            full_width=True,
        )
    else:
        year_slider = None
    mo.vstack(
        [
            *dim_pickers.values(),
            *([region_picker] if _regions else []),
            *([year_slider] if year_slider is not None else []),
        ]
    )
    return data_dims, dim_pickers, region_picker, year_slider


@app.cell
def _(
    REGION_COLUMN,
    YEAR_COLUMN,
    data_dims,
    dim_pickers,
    joined,
    region_picker,
    year_slider,
):
    selection = joined
    for _dim, _values in dim_pickers.value.items():
        selection = selection[selection[_dim].isin(_values)]
    if REGION_COLUMN in selection:
        selection = selection[selection[REGION_COLUMN].isin(region_picker.value)]
    if year_slider is not None:
        _start, _end = year_slider.value
        selection = selection[selection[YEAR_COLUMN].between(_start, _end)]
    selection = selection.assign(
        item=selection[data_dims].astype(str).agg(".".join, axis=1) if data_dims else "value"
    )
    return (selection,)


@app.cell
def _(REGION_COLUMN, YEAR_COLUMN, file_name, mo, px, selection):
    mo.stop(selection.empty, mo.md("Nothing selected."))
    mo.stop(
        YEAR_COLUMN not in selection,
        mo.vstack(
            [mo.md(f"`{file_name}` has no years, showing the values."), mo.ui.table(selection)]
        ),
    )
    _facets = (
        {
            "facet_col": REGION_COLUMN,
            "facet_col_wrap": 4,
            "category_orders": {
                REGION_COLUMN: sorted(selection[REGION_COLUMN].unique()),
                "data set": ["old", "new"],
            },
        }
        if REGION_COLUMN in selection
        else {"category_orders": {"data set": ["old", "new"]}}
    )
    _has_regions = REGION_COLUMN in selection
    _rows = -(-selection[REGION_COLUMN].nunique() // 4) if _has_regions else 1
    _long = selection.melt(
        id_vars=[YEAR_COLUMN, "item", *([REGION_COLUMN] if _has_regions else [])],
        value_vars=["old", "new"],
        var_name="data set",
    ).sort_values(YEAR_COLUMN)
    values_figure = px.line(
        _long,
        x=YEAR_COLUMN,
        y="value",
        color="item",
        line_dash="data set",
        markers=True,
        height=250 * _rows + 150,
        title=f"{file_name}: old (solid) and new (dashed)",
        **_facets,
    ).update_yaxes(matches=None, showticklabels=True)
    relative_figure = px.line(
        selection.sort_values(YEAR_COLUMN),
        x=YEAR_COLUMN,
        y="rel_diff",
        color="item",
        markers=True,
        height=250 * _rows + 150,
        labels={"rel_diff": "(new - old) / |old|"},
        title=f"{file_name}: relative difference",
        **_facets,
    ).update_yaxes(matches=None, showticklabels=True, tickformat=".1%")
    mo.vstack([values_figure, relative_figure])
    return


@app.cell
def _(mo, selection):
    mo.ui.table(
        selection.drop(columns="item"),
        page_size=10,
        selection=None,
        label="Selected values",
    )
    return


if __name__ == "__main__":
    app.run()
