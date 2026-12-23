import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import flodym as fd
import flodym.export as fde
import numpy as np
import plotly.colors as plc
import plotly.graph_objects as go
import plotly.io as pio
from matplotlib import pyplot as plt
from pydantic import PrivateAttr, model_validator

from remind_mfa.common.common_config import VisualizationCfg
from remind_mfa.common.common_mappings import CommonDisplayNames
from remind_mfa.common.data_transformations import broadcast_trailing_dimensions
from remind_mfa.common.figure_index import write_figure_index
from remind_mfa.common.helpers import RemindMFABaseModel
from remind_mfa.common.stock_extrapolation import StockExtrapolation

if TYPE_CHECKING:
    from remind_mfa.common.common_model import CommonModel

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')


# Flow colors and legend labels shared by the material-specific Sankey diagrams
SANKEY_COLORS = {
    "production": "#EDC948",
    "use": "#D4965B",
    "eol": "#499894",
    "recycling": "#86BCB6",
    "losses": "#E15759",
    "trade": "#D37295",
    "atmosphere": "#84A3F8",
}
SANKEY_LEGEND_LABELS = {
    "production": "Production",
    "use": "Use",
    "eol": "End-of-Life",
    "recycling": "Recycling",
    "losses": "Losses & Waste",
    "trade": "Trade",
    "atmosphere": "Atmosphere",
}
# Hue and saturation of SANKEY_COLORS["use"]; flows to and from use are split by end use,
# with the lightness varied
SANKEY_USE_HUE_SATURATION = (29, 58)


class SankeyColorRule(NamedTuple):
    """Sankey flows from any of from_processes or to any of to_processes are colored as category."""

    category: str
    """Key of SANKEY_COLORS."""
    from_processes: tuple[str, ...] = ()
    to_processes: tuple[str, ...] = ()


SANKEY_TRADE_COLOR_RULE = SankeyColorRule("trade", ("imports",), ("exports",))


def bypass_flows(mfa: fd.MFASystem, bypasses: list[tuple[str, str, str]]) -> fd.MFASystem:
    """Copy of the MFA system with intermediate processes bypassed, e.g. for Sankey diagrams.

    For each (from_process, via_process, to_process), the flows from_process => via_process
    and via_process => to_process are replaced by a single flow from_process => to_process
    carrying the values of the first flow. The original MFA system is left unchanged.
    """
    flows = dict(mfa.flows)
    for from_process, via_process, to_process in bypasses:
        first = flows.pop(f"{from_process} => {via_process}")
        second = flows.pop(f"{via_process} => {to_process}")
        name = f"{from_process} => {to_process}"
        flows[name] = first.model_copy(update={"name": name, "to_process": second.to_process})
    return mfa.model_copy(update={"flows": flows})


class CommonVisualizer(RemindMFABaseModel):
    cfg: VisualizationCfg
    display_names: CommonDisplayNames

    _model: CommonModel | None = PrivateAttr(default=None)
    _figures: dict[str, Any] = PrivateAttr(default_factory=dict)

    @property
    def figures(self) -> dict[str, Any]:
        """Figures produced so far, keyed by their file base name.

        Filled by every plotting call whether or not figures are shown or saved.
        """
        return self._figures

    @model_validator(mode="after")
    def set_plotly_renderer(self):
        if self.cfg.plotting_engine == "plotly":
            pio.renderers.default = self.cfg.plotly_renderer
        return self

    def visualize(self, model: CommonModel):
        if not self.cfg.do_visualize:
            return
        self._model = model
        self.visualize_common()
        self.visualize_custom()
        self.stop_and_show()
        self.write_figure_index()

    def visualize_common(self):
        if self.cfg.gdp.do_visualize:
            self.visualize_gdppc(
                self._model.future_mfa, change=False, per_capita=self.cfg.gdp.per_capita
            )
        if self.cfg.use_stock.do_visualize:
            self.visualize_use_stock(mfa=self._model.future_mfa, subplots_by_end_use=True)
            self.visualize_use_stock(mfa=self._model.future_mfa, subplots_by_end_use=False)
        if self.cfg.trade.do_visualize:
            self.visualize_trade(self._model.future_mfa)
            self.visualize_net_trade(self._model.future_mfa)
        if self.cfg.sankey.do_visualize:
            self.visualize_sankey(self._model.future_mfa)
        if self.cfg.consumption.do_visualize:
            self.visualize_consumption(mfa=self._model.future_mfa)
        if self.cfg.end_use_split.do_visualize:
            self.visualize_end_use_split(regional=True)
            self.visualize_end_use_split(regional=False)
        if self.cfg.extrapolation.do_visualize:
            self.visualize_extrapolation()
            self.visualize_extrapolation_functions(stock_handler=self._model.stock_handler)
        if self._model.cfg.transience.transience_run:
            self.visualize_transience_inflow(model=self._model, subplot_dim="EU-MFA_Good")
            self.visualize_transience_inflow(model=self._model)
            self.visualize_transience_outflow(model=self._model, subplot_dim="EU-MFA_Good")
            self.visualize_transience_outflow(model=self._model)

    def visualize_custom(self):
        """To be overwritten by model subclasses"""

    def _show_and_save_plotly(self, fig: go.Figure, base_name: str):
        self._figures[base_name] = fig
        if self.cfg.do_save_figs:
            fig.write_image(self.figure_path(base_name))
        if self.cfg.do_save_figs_html:
            self._save_figure_html(fig, base_name)
        if self.cfg.do_show_figs:
            fig.show()

    def _save_figure_html(self, fig: go.Figure, base_name: str) -> None:
        """Save a plotly figure as a standalone HTML file next to the other figure exports."""
        fig.write_html(
            self.figure_path(base_name, extension="html"),
            include_plotlyjs="directory",
            full_html=True,
            config={"responsive": True},
            auto_open=False,
        )

    def write_figure_index(self) -> Path | None:
        """Write the index page listing all HTML figures of this run.

        With bundled export the index covers the whole batch, i.e. all models run so
        far and thus is written into the parent batch folder;
        otherwise it is written into the run folder.
        """
        if not self.cfg.do_save_figs_html:
            return None
        data_writer = self._model.data_writer
        run_path = Path(data_writer.run_path())
        root = run_path.parent if data_writer.cfg.bundle_export else run_path
        return write_figure_index(root)

    def visualize_sankey(self, mfa: fd.MFASystem):
        plotter = fde.PlotlySankeyPlotter(
            mfa=mfa, display_names=self.display_names.dct, **self.cfg.sankey.plotter_args
        )
        fig = plotter.plot()

        fig.update_layout(
            # title_text=f"Steel Flows ({', '.join([str(v) for v in self.cfg.sankey.plotter_args['slice_dict'].values()])})",
            font_size=20,
        )

        self._show_and_save_plotly(fig, base_name="sankey")

    def _plot_styled_sankey(
        self,
        mfa: fd.MFASystem,
        color_rules: list[SankeyColorRule],
        legend_categories: list[str],
        end_use_dim: str = "End Use",
    ):
        """Vertical Sankey diagram with a unified style across materials.

        Flows are colored as production by default, then by color_rules and the trade rule,
        with later rules taking precedence. Flows to and from use are colored by end use.
        Keys in legend_categories refer to SANKEY_COLORS.
        """
        flow_color_dict = {"default": SANKEY_COLORS["production"]}
        for rule in color_rules + [SANKEY_TRADE_COLOR_RULE]:
            flow_color_dict.update(
                {
                    fn: SANKEY_COLORS[rule.category]
                    for fn, f in mfa.flows.items()
                    if f.from_process.name in rule.from_processes
                    or f.to_process.name in rule.to_processes
                }
            )

        end_uses = mfa.dims[end_use_dim].items
        hue, saturation = SANKEY_USE_HUE_SATURATION
        lightnesses = np.linspace(80, 40, len(end_uses)) if len(end_uses) > 1 else [59]
        end_use_colors = [f"hsl({hue},{saturation}%,{l:.0f}%)" for l in lightnesses]
        flow_color_dict.update(
            {
                fn: (end_use_dim, end_use_colors)
                for fn, f in mfa.flows.items()
                if f.from_process.name == "use" or f.to_process.name == "use"
            }
        )

        self.cfg.sankey.plotter_args.update(
            {
                "flow_color_dict": flow_color_dict,
                "node_color_dict": {"default": "#CCCCCC", "use": "#999999"},
            }
        )

        plotter = fde.PlotlySankeyPlotter(
            mfa=mfa, display_names=self.display_names.dct, **self.cfg.sankey.plotter_args
        )
        links = plotter._get_links_dict()
        nodes = plotter._get_nodes_dict()
        nodes.update(
            {
                "pad": 15,
                "thickness": 20,
            }
        )
        fig = go.Figure(
            go.Sankey(
                arrangement="snap",
                link=links,
                node=nodes,
                orientation="v",
                textfont={
                    "size": 12,
                    "shadow": "0px 0px 0px rgba(0,0,0,0)",
                },
            )
        )

        legend_entries = [
            ("categories", None, SANKEY_COLORS[c], SANKEY_LEGEND_LABELS[c])
            for c in legend_categories
        ]
        legend_entries += [
            ("end_uses", "Use", color, end_use) for end_use, color in zip(end_uses, end_use_colors)
        ]
        for group, group_title, color, label in legend_entries:
            fig.add_trace(
                go.Scatter(
                    mode="markers",
                    x=[None],
                    y=[None],
                    marker=dict(size=10, color=color, symbol="square"),
                    name=label,
                    legendgroup=group,
                    legendgrouptitle_text=group_title,
                )
            )

        fig.update_layout(
            legend_traceorder="grouped",
            legend_tracegroupgap=20,
            font_size=12,
            showlegend=True,
            plot_bgcolor="rgba(0,0,0,0)",
        )
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)

        self._show_and_save_plotly(fig, base_name="sankey")

    def figure_path(self, base_name: str, extension: str = "png") -> str:
        figures_dir = os.path.join(self._model.data_writer.run_path(), "figures")
        os.makedirs(figures_dir, exist_ok=True)
        # base_name may carry a flow or parameter name such as "reclmech => aux_recyclate_market",
        # which is not a valid file name on all platforms.
        safe_name = _INVALID_FILENAME_CHARS.sub("_", base_name.replace(" => ", "_to_")).strip()
        return os.path.join(figures_dir, f"{safe_name}.{extension}")

    def plot_and_save_figure(self, plotter: fde.ArrayPlotter, base_name: str, do_plot: bool = True):
        if do_plot:
            plotter.plot()
        self._figures[base_name] = plotter.fig
        if self.cfg.do_show_figs:
            plotter.show()
        if self.cfg.do_save_figs:
            plotter.save(self.figure_path(base_name), width=2200, height=1300, scale=3)
        if self.cfg.do_save_figs_html:
            self._save_figure_html(plotter.fig, base_name)

    def stop_and_show(self):
        if self.cfg.plotting_engine == "pyplot" and self.cfg.do_show_figs:
            plt.show()

    @property
    def plotter_class(self):
        if self.cfg.plotting_engine == "plotly":
            return fde.PlotlyArrayPlotter
        elif self.cfg.plotting_engine == "pyplot":
            return fde.PyplotArrayPlotter
        else:
            raise ValueError(f"Unknown plotting engine: {self.cfg.plotting_engine}")

    def visualize_use_stock(
        self, mfa: fd.MFASystem, stock: fd.FlodymArray, subplot_dim: str = None
    ):
        """Visualize the use stock. If subplot_dim is not None, a separate plot for each item in the given dimension is created. Otherwise, one accumulated plot is generated."""
        per_capita = self.cfg.use_stock.per_capita

        population = mfa.parameters["population"]
        x_array = None
        linecolor_dim = "Region"

        pc_str = " pC" if per_capita else ""
        x_label = "Year"
        y_label = f"Stock{pc_str} [t]"
        title = f"Stocks{pc_str}"
        if self.cfg.use_stock.over_gdp:
            title = title + f" over GDP{pc_str}"
            x_label = f"GDP/PPP{pc_str} [2005 USD]"
            x_array = mfa.parameters["gdppc"]
            if not per_capita:
                # get global GDP per capita
                x_array = x_array * population

        dimlist = ["t", "r"]
        if subplot_dim is not None:
            subplot_dimletter = next(
                dimlist.letter for dimlist in mfa.dims.dim_list if dimlist.name == subplot_dim
            )
            dimlist.append(subplot_dimletter)
        # sum over all dimensions except time, subplot_dim and linecolor_dim
        other_dimletters = tuple(letter for letter in stock.dims.letters if letter not in dimlist)
        for dimletter in other_dimletters:
            stock = stock.sum_over(dimletter)

        # Remove stocks below a threshold to avoid plots being dominated by very small regions with bad data.
        # pop_threshold = 1e6
        # current_pop = population[{"t": mfa.dims["h"].items[-1]}]
        # current_pop = current_pop.cast_values_to(stock.dims)
        # stock.values[current_pop < pop_threshold] = 0

        if per_capita:
            stock = stock / population

        fig, ap_scatter_stock = self.plot_history_and_future(
            mfa=mfa,
            data_to_plot=stock,
            subplot_dim=subplot_dim,
            x_array=x_array,
            linecolor_dim=linecolor_dim,
            x_label=x_label,
            y_label=y_label,
            title=title,
        )

        # Adjust x-axis
        if self.cfg.use_stock.over_gdp:
            if self.cfg.plotting_engine == "plotly":
                fig.update_xaxes(title=x_label, type="log")
            elif self.cfg.plotting_engine == "pyplot":
                for ax in fig.get_axes():
                    ax.set_xscale("log")
                    ax.set_xlabel(x_label)

        self.plot_and_save_figure(
            ap_scatter_stock,
            f"stocks_global_by_region{'_and_' + subplot_dim if subplot_dim is not None else ''}{'_per_capita' if per_capita else ''}",
            do_plot=False,
        )

    def plot_history_and_future(
        self,
        mfa: fd.MFASystem,
        data_to_plot: fd.FlodymArray,
        subplot_dim: str | None = None,
        x_array: fd.FlodymArray | None = None,
        linecolor_dim: str | None = None,
        x_label: str | None = None,
        y_label: str | None = None,
        title: str | None = None,
        future_stock: bool = True,
        **kwargs,
    ):

        colors = plc.qualitative.Dark24 * 20
        if linecolor_dim:
            dimletter = next(
                dimlist.letter for dimlist in mfa.dims.dim_list if dimlist.name == linecolor_dim
            )
            n_linecolor_dim = data_to_plot.dims[dimletter].len
        else:
            n_linecolor_dim = 1

        colors = (
            colors[:n_linecolor_dim]  # future (dotted) color
            + colors[:n_linecolor_dim]  # historical (solid) color
            + ["black" for _ in range(n_linecolor_dim)]  # dot color
        )

        # data preparation
        hist = data_to_plot[{"t": mfa.dims["h"]}]
        last_year_dim = fd.Dimension(
            name="Last Historical Year", letter="l", items=[mfa.dims["h"].items[-1]]
        )
        scatter = hist[{"h": last_year_dim}]
        if x_array is None:
            hist_x_array = None
            scatter_x_array = None
        else:
            hist_x_array = x_array[{"t": mfa.dims["h"]}]
            scatter_x_array = hist_x_array[{"h": last_year_dim}]

        # Future stock (dotted)
        ap = self.plotter_class(
            array=data_to_plot,
            intra_line_dim="Time",
            linecolor_dim=linecolor_dim,
            subplot_dim=subplot_dim,
            x_array=x_array,
            title=title,
            color_map=colors,
            line_type="dot",
            suppress_legend=True,
            **kwargs,
        )
        fig = ap.plot()

        # Historical stock (solid)
        ap = self.plotter_class(
            array=hist,
            intra_line_dim="Historical Time",
            linecolor_dim=linecolor_dim,
            subplot_dim=subplot_dim,
            x_array=hist_x_array,
            color_map=colors,
            fig=fig,
            **kwargs,
        )
        fig = ap.plot()

        if not future_stock:
            # Hack to remove future line from the plot, but keep the axis range
            colors = ["rgba(0,0,0,0)"] * len(colors)

        # Last historical year (dot)
        ap = self.plotter_class(
            array=scatter,
            intra_line_dim="Last Historical Year",
            linecolor_dim=linecolor_dim,
            subplot_dim=subplot_dim,
            x_array=scatter_x_array,
            xlabel=x_label,
            ylabel=y_label,
            fig=fig,
            chart_type="scatter",
            color_map=colors,
            suppress_legend=True,
            **kwargs,
        )
        fig = ap.plot()

        return fig, ap

    def _get_regional_vs_global_params(self, regional: bool):
        if regional:
            subplot_dim = {"subplot_dim": "Region"}
            summing_func = lambda l: l
            name_str = "regional"
        else:
            subplot_dim = {}
            summing_func = lambda l: l.sum_over("r")
            name_str = "global"
        return subplot_dim, summing_func, name_str

    def visualize_extrapolation_functions(self, stock_handler: StockExtrapolation):
        extrapolation = stock_handler.extrapolation
        fit_prms = extrapolation.fit_prms

        log_gdppc = np.log10(stock_handler.gdppc.values)
        gdppc = np.logspace(np.min(log_gdppc), np.max(log_gdppc), self._model.dims["t"].len)
        gdppc = broadcast_trailing_dimensions(gdppc, stock_handler.dims_out)
        predictor = stock_handler.get_predictor(gdppc)

        def to_flodym(np_array, name=None):
            fda = fd.FlodymArray(dims=stock_handler.dims_out, values=np_array, name=name)
            first_region = self._model.dims["r"].items[0]
            fda = fda[first_region]
            return fda

        prms = [fit_prms[np.newaxis, ..., i] for i in range(extrapolation.n_prms)]

        values = extrapolation.func(predictor, prms)
        array = to_flodym(values)
        x_array = to_flodym(predictor, "GDPpC")

        ap = self.plotter_class(
            array=array,
            intra_line_dim="Time",
            title="Stock regression function",
            x_array=x_array,
            linecolor_dim="u",
        )
        fig = ap.plot()

        self.plot_and_save_figure(
            ap,
            "regression_function",
            do_plot=False,
        )

    def visualize_trade(
        self, mfa: fd.MFASystem, linecolor_dims: dict[str, str | None] | None = None
    ):

        for name, trade in mfa.trade_set.markets.items():
            imports = trade.imports
            exports = trade.exports

            linecolor_dim = linecolor_dims[name] if linecolor_dims is not None else None
            linecolor_dim_letter = (
                imports.dims[linecolor_dim].letter if linecolor_dim is not None else None
            )
            dimlist = [
                "t",
                "r",
            ] + ([linecolor_dim_letter] if linecolor_dim_letter is not None else [])
            imports = imports.sum_to(dimlist)
            exports = exports.sum_to(dimlist)

            if linecolor_dim is not None:
                n_colors = mfa.dims[linecolor_dim].len
                imports = imports.cumsum(dim_letter=linecolor_dim_letter)
                exports = exports.cumsum(dim_letter=linecolor_dim_letter)
                chart_type = "area"
            else:
                n_colors = 1
                chart_type = "line"
            colors = plc.qualitative.Dark24[:n_colors] * 2
            ap_imports = self.plotter_class(
                array=imports,
                intra_line_dim="Time",
                subplot_dim="Region",
                linecolor_dim=linecolor_dim,
                display_names=self.display_names.dct,
                color_map=colors,
                chart_type=chart_type,
            )
            fig = ap_imports.plot()
            ap_exports = self.plotter_class(
                array=-exports,
                intra_line_dim="Time",
                subplot_dim="Region",
                linecolor_dim=linecolor_dim,
                display_names=self.display_names.dct,
                title=f"{name} Trade",
                ylabel="Trade (Exports negative)",
                suppress_legend=True,
                fig=fig,
                color_map=colors,
                chart_type=chart_type,
            )
            fig = ap_exports.plot()
            self.plot_and_save_figure(ap_exports, f"trade_{name}", do_plot=False)

    def visualize_net_trade(
        self, mfa: fd.MFASystem, linecolor_dims: dict[str, str | None] | None = None
    ):

        for name, trade in mfa.trade_set.markets.items():
            net_imports = trade.net_imports
            self.visualize_fdarr(
                mfa=mfa,
                flow=net_imports,
                name=name + " Net Imports",
                linecolor_dim=linecolor_dims[name] if linecolor_dims is not None else None,
                regional=True,
                shared_yaxes=True,
            )

    def visualize_end_use_split(self, regional: bool = True, end_use_letter: str = "u"):

        subplot_dim, summing_func, name_str = self._get_regional_vs_global_params(regional)

        consumption = summing_func(
            self._model.future_mfa.stocks["use"].inflow.sum_to(("t", "r", end_use_letter))
        )
        end_use_split = consumption.get_shares_over(end_use_letter)
        end_use_split = end_use_split.cumsum(dim_letter=end_use_letter)

        ap_end_use_split = self.plotter_class(
            array=end_use_split,
            intra_line_dim="Time",
            **subplot_dim,
            linecolor_dim=self._model.dims[end_use_letter].name,
            xlabel="Year",
            ylabel="End-Use Split [%]",
            display_names=self.display_names.dct,
            title=f"Product demand end-use splits ({name_str})",
            chart_type="area",
        )

        self.plot_and_save_figure(ap_end_use_split, f"end_use_split_{name_str}")

    def visualize_fdarr(
        self,
        mfa: fd.MFASystem,
        flow: fd.FlodymArray,
        name: str,
        regional: bool = True,
        per_capita: bool = False,
        linecolor_dim: str | None = None,
        shared_yaxes: bool = False,
        y_unit: str = "t",
        scale: float = 1.0,
    ):
        population = mfa.parameters["population"]
        if per_capita:
            flow = flow / population
        pc_str = "pC" if per_capita else ""
        subplot_dim, summing_func, regional_tag = self._get_regional_vs_global_params(regional)

        linecolor_dim_letter = mfa.dims[linecolor_dim].letter if linecolor_dim is not None else None
        dimlist = [
            "t",
            "r",
        ] + ([linecolor_dim_letter] if linecolor_dim_letter is not None else [])
        flow = summing_func(flow.sum_to(dimlist))
        if scale != 1.0:
            flow = flow * scale

        fig, ap_flow = self.plot_history_and_future(
            mfa=mfa,
            data_to_plot=flow,
            **subplot_dim,
            x_array=None,
            linecolor_dim=linecolor_dim,
            x_label="Year",
            y_label=f"{name} [{y_unit}]",
            title=f"{name} {pc_str} {regional_tag}",
            line_label=name if linecolor_dim is None else None,
        )

        if shared_yaxes:
            y_vals = [
                y for trace in fig.data if trace.y is not None for y in trace.y if y is not None
            ]
            if y_vals:
                y_min, y_max = min(y_vals), max(y_vals)
                margin = (y_max - y_min) * 0.05
                fig.update_yaxes(range=[y_min - margin, y_max + margin])

        self.plot_and_save_figure(ap_flow, f"{name}_{pc_str}_{regional_tag}", do_plot=False)

    def visualize_fdarr_stacked(
        self,
        mfa: fd.MFASystem,
        flow: fd.FlodymArray,
        name: str,
        linecolor_dim: str,
        regional: bool = True,
        per_capita: bool = False,
    ):

        population = mfa.parameters["population"]
        if per_capita:
            flow = flow / population
        pc_str = "pC" if per_capita else ""
        subplot_dim, summing_func, regional_tag = self._get_regional_vs_global_params(regional)

        linecolor_dim_letter = mfa.dims[linecolor_dim].letter
        dimlist = [
            "t",
            "r",
        ] + [linecolor_dim_letter]
        flow = summing_func(flow.sum_to(dimlist))
        flow_stacked = flow.cumsum(dim_letter=linecolor_dim_letter)

        ap = self.plotter_class(
            array=flow_stacked,
            intra_line_dim="Time",
            **subplot_dim,
            linecolor_dim=linecolor_dim,
            chart_type="area",
            display_names=self.display_names.dct,
            xlabel="Year",
            ylabel=f"{name} [t]",
            title=f"{name} {pc_str} {regional_tag}",
        )
        fig = ap.plot()
        self.plot_and_save_figure(ap, f"{name}_stacked_{pc_str}_{regional_tag}", do_plot=False)

    def visualize_extrapolation(
        self,
        subplot_dim: str = "Region",
        linecolor_dim: str | None = None,
        show_extrapolation: bool = True,
        show_future: bool = True,
    ):
        mfa = self._model.future_mfa
        per_capita = self.cfg.use_stock.per_capita
        population = self._model.parameters["population"]
        stock = self._model.stock_handler.stocks * self._model.end_use_specific_sat_level
        extrapolation = (
            self._model.stock_handler.fitted_regression * self._model.end_use_specific_sat_level
        )
        x_array = None

        pc_str = "pC" if per_capita else ""
        x_label = "Year"
        y_label = f"Stock{pc_str} [t]"
        title = "Stock Extrapolation: Historical and Projected vs Pure Prediction"
        if self.cfg.use_stock.over_gdp:
            title = title + f" over GDP{pc_str}"
            x_label = f"GDP/PPP{pc_str} [2005 USD]"
            x_array = self._model.parameters["gdppc"]
            if not per_capita:
                x_array = x_array * population

        dimlist = ["t"]
        if subplot_dim is not None:
            subplot_dimletter = next(
                dimlist.letter for dimlist in mfa.dims.dim_list if dimlist.name == subplot_dim
            )
            dimlist.append(subplot_dimletter)
        if linecolor_dim is not None:
            linecolor_dimletter = next(
                dimlist.letter for dimlist in mfa.dims.dim_list if dimlist.name == linecolor_dim
            )
            dimlist.append(linecolor_dimletter)
        stock = stock.sum_to(dimlist)
        extrapolation = extrapolation.sum_to(dimlist)

        if per_capita:
            stock_to_plot = stock / population
            extrapolation_to_plot = extrapolation
        else:
            stock_to_plot = stock
            extrapolation_to_plot = extrapolation * population

        fig, ap = self.plot_history_and_future(
            mfa=mfa,
            data_to_plot=stock_to_plot,
            subplot_dim=subplot_dim,
            linecolor_dim=linecolor_dim,
            x_array=x_array,
            x_label=x_label,
            y_label=y_label,
            title=title,
            line_label="Historical + Modelled Future" if linecolor_dim is None else None,
            future_stock=show_future,
        )

        if show_extrapolation:
            ap = self.plotter_class(
                array=extrapolation_to_plot,
                intra_line_dim="Time",
                subplot_dim=subplot_dim,
                linecolor_dim=linecolor_dim,
                x_array=x_array,
                title=title,
                fig=fig,
                line_type="dot",
                line_label="Pure Extrapolation" if linecolor_dim is None else None,
                color_map=(
                    ap.color_map * 2
                    if linecolor_dim is not None
                    else ["red"] * len(ap.color_map) * 2
                ),
                suppress_legend=True if linecolor_dim is not None else False,
            )
            fig = ap.plot()

        if self.cfg.plotting_engine == "plotly" and self.cfg.use_stock.over_gdp:
            fig.update_xaxes(title=x_label, type="log")
        elif self.cfg.plotting_engine == "pyplot" and self.cfg.use_stock.over_gdp:
            for ax in fig.get_axes():
                ax.set_xscale("log")
                ax.set_xlabel(x_label)

        extrapolation_name = "_extrapolation" if show_extrapolation else ""
        future_name = "_projection" if show_future else "_historical"
        linecolor_str = f"_by_{linecolor_dim}" if linecolor_dim is not None else ""
        subplot_str = f"_by_{subplot_dim}" if subplot_dim is not None else ""
        over_str = "_overGDP" if self.cfg.use_stock.over_gdp else "_overTime"
        self.plot_and_save_figure(
            ap,
            f"stocks{extrapolation_name}{future_name}{subplot_str}{linecolor_str}{over_str}",
            do_plot=False,
        )

    def visualize_gdppc(self, mfa: fd.MFASystem, change=False, per_capita=False):
        gdppc = mfa.parameters["gdppc"]
        if not per_capita:
            gdppc = gdppc * mfa.parameters["population"]
        if change:
            gdppc = gdppc.apply(np.diff, kwargs={"axis": 0, "prepend": 0})
            first_year, second_year = gdppc.dims["t"].items[:2]
            gdppc[first_year] = gdppc[second_year]
        ap = self.plotter_class(
            array=gdppc,
            intra_line_dim="Time",
            linecolor_dim="Region",
            display_names=self.display_names.dct,
            title=f"GDP{' per capita' if per_capita else ''}{' growth rate' if change else ''}",
        )
        fig = ap.plot()
        if change:
            self.plot_and_save_figure(ap, "gdppc_change", do_plot=False)
        else:
            fig.update_yaxes(type="log")
            self.plot_and_save_figure(ap, "gdppc", do_plot=False)

    def visualize_transience_inflow(
        self,
        model: CommonModel,
        subplot_dim: str = None,
        EU_region: str = "EUR",
        inflow: fd.FlodymArray = None,
    ):
        # visualize comparison of in-use stock inflow for EUR region between REMIND-MFA and EU-MFA data
        if inflow is None:
            inflow = model.future_mfa.stocks["use"].inflow[
                {"r": EU_region, "u": model.dims["f"], "t": model.dims["v"]}
            ]
        demand_REMIND_MFA = model.future_mfa.demand_REMIND_MFA
        demand_EU_MFA = model.future_mfa.demand_EU_MFA
        dimlist = ["v"]
        if subplot_dim is not None:
            subplot_dimletter = next(
                dimlist.letter for dimlist in model.dims.dim_list if dimlist.name == subplot_dim
            )
            dimlist.append(subplot_dimletter)
        inflow = inflow.sum_to(dimlist)
        demand_REMIND_MFA = demand_REMIND_MFA.sum_to(dimlist)
        demand_EU_MFA = demand_EU_MFA.sum_to(dimlist)

        ap = self.plotter_class(
            array=demand_REMIND_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            line_label="REMIND-MFA",
            title="Comparison of in-use stock inflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Demand [t]",
        )
        fig = ap.plot()
        ap_2 = self.plotter_class(
            array=demand_EU_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            fig=fig,
            line_type="dot",
            line_label="EU-MFA",
            color_map=ap.color_map * 2,
            title="Comparison of in-use stock inflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Demand [t]",
        )
        fig = ap_2.plot()
        ap_3 = self.plotter_class(
            array=inflow,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            fig=fig,
            line_type="dash",
            line_label="Inflow (for reference)",
            color_map=ap.color_map * 2,
            title="Comparison of in-use stock inflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Demand [t]",
        )
        fig = ap_3.plot()
        self._show_and_save_plotly(
            fig,
            base_name=f"transience_comparison_total_demand{'_by_' + subplot_dim if subplot_dim is not None else ''}",
        )

    def visualize_transience_outflow(
        self,
        model: CommonModel,
        EU_region: str = "EUR",
        subplot_dim: str = None,
        inflow: fd.FlodymArray = None,
    ):
        # visualize comparison of in-use stock outflow for EUR region between REMIND-MFA and EU-MFA data
        if inflow is None:
            inflow = model.future_mfa.stocks["use"].inflow[
                {"r": EU_region, "u": model.dims["f"], "t": model.dims["v"]}
            ]
        outflow_REMIND_MFA = model.future_mfa.stock_outflow_REMIND_MFA
        outflow_EU_MFA = model.future_mfa.stock_outflow_EU_MFA
        dimlist = ["v"]
        if subplot_dim is not None:
            subplot_dimletter = next(
                dimlist.letter for dimlist in model.dims.dim_list if dimlist.name == subplot_dim
            )
            dimlist.append(subplot_dimletter)
        inflow = inflow.sum_to(dimlist)
        outflow_REMIND_MFA = outflow_REMIND_MFA.sum_to(dimlist)
        outflow_EU_MFA = outflow_EU_MFA.sum_to(dimlist)

        ap = self.plotter_class(
            array=outflow_REMIND_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            line_label="REMIND-MFA",
            title="Comparison of in-use stock outflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Stock outflow [t]",
        )
        fig = ap.plot()
        ap_2 = self.plotter_class(
            array=outflow_EU_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            fig=fig,
            line_type="dot",
            line_label="EU-MFA",
            color_map=ap.color_map * 2,
            title="Comparison of in-use stock outflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Stock outflow [t]",
        )
        fig = ap_2.plot()
        ap_3 = self.plotter_class(
            array=inflow,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            fig=fig,
            line_type="dash",
            line_label="Inflow (for reference)",
            color_map=ap.color_map * 2,
            title="Comparison of in-use stock outflow for EUR region between REMIND-MFA and EU-MFA data",
            xlabel="Year",
            ylabel="Stock outflow [t]",
        )
        fig = ap_3.plot()
        self._show_and_save_plotly(
            fig,
            base_name=f"transience_comparison_stock_outflow{'_by_' + subplot_dim if subplot_dim is not None else ''}",
        )

    def visualize_transience_eol_parameters(
        self,
        model: CommonModel,
        parameter_EU_MFA: fd.FlodymArray,
        parameter_REMIND_MFA: fd.FlodymArray,
        subplot_dim: str = None,
        linecolor_dim: str = None,
    ):
        # visualize comparison of EOL parameters for EUR region between REMIND-MFA and EU-MFA data
        if linecolor_dim is not None:
            n_colors = parameter_REMIND_MFA.dims[linecolor_dim].len
        else:
            n_colors = 1
        colors = plc.qualitative.Dark24[:n_colors] * 2

        ap = self.plotter_class(
            array=parameter_REMIND_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            linecolor_dim=linecolor_dim,
            color_map=colors,
        )
        fig = ap.plot()
        ap_2 = self.plotter_class(
            array=parameter_EU_MFA,
            intra_line_dim="EU-MFA_Time",
            subplot_dim=subplot_dim,
            linecolor_dim=linecolor_dim,
            fig=fig,
            line_type="dot",
            color_map=colors,
            title=f"Comparison of {parameter_REMIND_MFA.name} for EUR region between REMIND-MFA and EU-MFA data (dotted)",
            xlabel="Year",
            ylabel="Parameter value",
        )
        fig = ap_2.plot()
        self._show_and_save_plotly(
            fig, base_name=f"transience_comparison_{parameter_REMIND_MFA.name}"
        )
