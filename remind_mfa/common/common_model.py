import copy
import logging
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Optional
import flodym as fd
import numpy as np

from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.common_config import CommonCfg
from remind_mfa.common.scenarios import ScenarioReader
from remind_mfa.common.common_definition import scenario_parameters as common_scn_prm_def
from remind_mfa.common.common_data_reader import CommonDataReader
from remind_mfa.common.common_mappings import CommonDisplayNames
from remind_mfa.common.common_export import CommonDataExporter
from remind_mfa.common.common_mfa_system import CommonMFASystem
from remind_mfa.common.common_definition import RemindMFADefinition
from remind_mfa.common.data_blending import blend_regional_with_global_mean
from remind_mfa.common.trade import TradeSet
from remind_mfa.common.parameter_extrapolation import ParameterExtrapolationManager
from remind_mfa.common.stock_extrapolation import StockExtrapolation

if TYPE_CHECKING:
    from remind_mfa.common.common_visualization import CommonVisualizer


class CommonModel[CfgT: CommonCfg]:

    ConfigCls = CommonCfg
    DataExporterCls = CommonDataExporter
    DisplayNamesCls = CommonDisplayNames
    HistoricalMFASystemCls = CommonMFASystem
    FutureMFASystemCls = CommonMFASystem
    custom_scn_prm_def = []
    cfg: CfgT

    @staticmethod
    def get_definition(cfg: CfgT, historical: bool) -> RemindMFADefinition:
        """Build the MFA definition. Overridden by each model."""
        return RemindMFADefinition(
            dimensions=[], processes=[], flows=[], stocks=[], parameters=[], trades=[]
        )

    do_stock_extrapolation_with_time_factor: bool = False
    # parameters for a static time-dependent penetration curve if desired.
    # Needed in `calculate_time_factor` if do_stock_extrapolation_with_time_factor is True.
    time_factor_prms = {"horizontal_shift_base": None, "growth_rate": None}

    def __init__(self, cfg: dict):
        self.cfg = self.ConfigCls(**cfg)
        self.set_definition()
        self.read_data()
        self.check_parameters()
        self.read_scenario_parameters()
        self.select_driver_scen()
        self.modify_parameters()
        self.calculate_derived_parameters()

    def run(self, future: bool = True):
        """Run the historical MFA and, optionally, the future MFA.

        Args:
            future: If False, stop after the historical MFA and the snapshot of the historical
                parameters, e.g. when a subclass computes the future MFA itself.
        """
        logging.info("Running historical MFA system...")
        self.historical_mfa = self.make_mfa(historical=True)
        self.historical_mfa.compute()
        self.historical_mfa.clear_recomputable_caches()

        logging.info("Extrapolating parameters...")
        self.transfer_historical_parameters()

        historical_trade = self.historical_mfa.trade_set

        # snapshot parameters before extrapolation, then extend them into the future
        self.historical_parameters = copy.deepcopy(self.parameters)
        if not future:
            return
        self.extrapolate_parameters()
        self.check_parameters()

        logging.info("Extrapolating in-use stock...")
        stock_projection = self.get_long_term_stock()

        logging.info("Running future MFA system...")
        self.future_mfa = self.make_mfa(historical=False)
        self.future_mfa.compute(stock_projection, historical_trade)
        self.future_mfa.clear_recomputable_caches()

    @property
    def name(self) -> str:
        return self.cfg.model.value

    def export(self):
        self.data_writer.export(model=self)

    def visualize(self):
        if not self.cfg.visualization.do_visualize:
            return
        self.visualizer.visualize(model=self)

    @cached_property
    def display_names(self) -> CommonDisplayNames:
        """Display names shared by the data exporter and the visualizer."""
        return self.DisplayNamesCls()

    @cached_property
    def data_writer(self) -> CommonDataExporter:
        """Data exporter of the model."""
        return self.DataExporterCls(cfg=self.cfg.export, display_names=self.display_names)

    @cached_property
    def visualizer(self) -> CommonVisualizer:
        """Visualizer of the model. Overridden by each model.

        Imported on first use, so plotting libraries are only loaded when visualizing.
        """
        from remind_mfa.common.common_visualization import CommonVisualizer

        return CommonVisualizer(cfg=self.cfg.visualization, display_names=self.display_names)

    def set_definition(self):
        self.definition_historical = self.get_definition(self.cfg, historical=True)
        self.definition_future = self.get_definition(self.cfg, historical=False)

    def read_data(self):
        self.data_reader = CommonDataReader(
            cfg=self.cfg,
            definition=self.definition_future,
            allow_missing_values=True,  # needed for at least steel scrap data and for bottom-up (cement)
            allow_extra_values=False,
        )
        self.dims = self.data_reader.read_dimensions(self.definition_future.dimensions)
        self.parameters = self.data_reader.read_parameters(
            self.definition_future.parameters, dims=self.dims
        )

    def check_parameters(self, exceptions: Optional[list] = None, raise_error: bool = False):
        """Check if all parameters are free of NaN and negative values after data read-in."""
        logging.info("Checking parameters for NaN and negative values...")
        exceptions = exceptions or []

        all_ok = True
        for name, prm in self.parameters.items():
            if name in exceptions:
                continue
            if np.any(np.isnan(prm.values)):
                msg = f"NaN values found in parameter '{name}'!"
                if raise_error:
                    raise ValueError(msg)
                logging.warning(msg)
                all_ok = False
            if np.any(prm.values < 0):
                msg = f"Negative values found in parameter '{name}'!"
                if raise_error:
                    raise ValueError(msg)
                logging.warning(msg)
                all_ok = False

        if all_ok:
            logging.info("Success - No NaN or negative values found in parameters.")

    def select_driver_scen(self):
        """Slice every parameter carrying a driver scenario (`S`) dimension to the selected scenario."""
        scen_name = self.scenario_parameters["driver_scen"]
        for prm_name, prm in list(self.parameters.items()):
            if "S" not in prm.dims.letters:
                continue
            slice = prm[{"S": scen_name}]
            self.parameters[prm_name] = fd.Parameter(dims=prm.dims.drop("S"))
            self.parameters[prm_name][...] = slice

    def get_scenario_parameter_definitions(self) -> list:
        """Definitions of the scenario parameters of the active model modules."""
        return common_scn_prm_def + self.custom_scn_prm_def

    def scenario_parameter_doc_groups(self) -> dict[str, list]:
        """Model-specific scenario parameter definitions for the docs, by subsection title.
        Includes the definitions of inactive model modules."""
        return {self.name.capitalize(): self.custom_scn_prm_def}

    def get_inactive_scenario_parameter_names(self) -> set[str]:
        """Names of scenario parameters of inactive model modules, whose scenario rows are skipped."""
        return set()

    def read_scenario_parameters(self):
        scenario_reader = ScenarioReader(
            name=self.cfg.model_switches.scenario,
            base_path=self.cfg.input.scenarios_path,
            model=self.cfg.model,
            dims=self.dims,
            parameter_definitions=self.get_scenario_parameter_definitions(),
            region_mappings_path=str(self.data_reader.region_mappings_path),
            inactive_parameters=self.get_inactive_scenario_parameter_names(),
        )
        self.scenario_parameters = scenario_reader.get_parameters()
        # scenario parameters used within the MFA systems
        self.parameters["n_trend_years"] = self.scenario_parameters["n_trend_years"]
        self.parameters["flow_approaching_time"] = self.scenario_parameters["flow_approaching_time"]

    def modify_parameters(self):
        """Manual changes to parameters. Called once at initialization."""
        pass

    def set_hibernation_share(
        self, value: float, dim_letter: str | None = None, items: list[str] | None = None
    ):
        """Set the parameter ``hibernation_share`` and document it as an assumption.

        Args:
            value (float): Share of the in-use outflow that remains in place as hibernating stock.
            dim_letter (str, optional): Letter of the dimension along which the share is set.
                Defaults to None, giving a scalar share for the whole in-use outflow.
            items (list[str], optional): Items of ``dim_letter`` that hibernate. All other items
                have no hibernation. Required if ``dim_letter`` is given.
        """
        description = (
            "Share of the in-use outflow that remains in place as hibernating stock (no longer "
            "used, but not demolished or recovered). Hibernating stock has no outflow."
        )
        if dim_letter is None:
            hibernation_share = fd.Parameter(dims=fd.DimensionSet(dim_list=[]))
            hibernation_share[...] = value
        else:
            assert items is not None, "items are required if dim_letter is given."
            dim = self.dims[dim_letter]
            hibernation_share = fd.Parameter(dims=self.dims[dim_letter,])
            for item in items:
                hibernation_share[item] = value
            description += (
                f" Applies only to the {dim.name} items {', '.join(items)}. "
                "Other items have no hibernation."
            )
        add_assumption_doc(
            type="expert guess", name="hibernation share", value=value, description=description
        )
        self.parameters["hibernation_share"] = hibernation_share

    def calculate_derived_parameters(self):
        """Derive parameters from other parameters. Called once at initialization, after
        `modify_parameters`. Must be re-called after any step that changes parameters
        (e.g. cement re-calls it after reconciliation), so derived values stay consistent
        with the current parameter set. Unlike `modify_parameters`, implementations must
        be idempotent: recompute outputs from inputs, never modify inputs in place."""
        pass

    def add_global_mean_target(
        self,
        name: str,
        weights: fd.FlodymArray,
        global_share: fd.FlodymArray,
        target_name: str | None = None,
    ) -> fd.Parameter:
        """Add a target of a parameter that blends its regional values with their weighted
        global mean.

        Values and weights are taken at the last historical year if they have a time dimension
        ('h' or 't'). The target is stored in the model parameters, where scenarios can refer to
        it by name.

        Args:
            name: Name of the parameter to derive the target from.
            weights: Weights of the regions in the global mean, e.g. the quantity the parameter
                is a ratio of.
            global_share: Value between 0 and 1 per region describing the extent to which the
                target reaches the global mean. One selects the global mean, zero keeps the
                regional value.
            target_name: Name of the target parameter. Defaults to `<name>_target`.

        Returns:
            The target parameter, with the dimensions of the parameter without time.
        """
        target_name = target_name or f"{name}_target"
        target = blend_regional_with_global_mean(
            regional_values=self.at_last_historical_year(self.parameters[name]),
            mean_weights=self.at_last_historical_year(weights),
            global_share=global_share,
            name=target_name,
        )
        self.parameters[target_name] = target
        return target

    def at_last_historical_year(self, array: fd.FlodymArray) -> fd.FlodymArray:
        """Slice an array at the last historical year if it has a time dimension ('h' or 't')."""
        last_historical_year = self.dims["h"].items[-1]
        for time_letter in ("h", "t"):
            if time_letter in array.dims.letters:
                return array[{time_letter: last_historical_year}]
        return array

    def extrapolate_parameters(self):
        """Extend parameters into the future, applying scenario targets and factors."""
        self.parameters = ParameterExtrapolationManager(
            self.dims["h"], self.dims["t"]
        ).apply_prm_extrapolation(self.parameters, self.scenario_parameters)

        # lifetime cohort extension requires future dimensions, so it is set after extrapolation
        self.parameters["lifetime_factor_cohort"] = self.get_lifetime_factor_cohort()

    def get_lifetime_factor_cohort(self) -> fd.Parameter:
        """Lifetime extension factor by age-cohort (nature). By default the scenario parameter
        `lifetime_factor_nature`; overwritten by models that derive it differently."""
        return self.parameters["lifetime_factor_nature"]

    def transfer_historical_parameters(self):
        """Transfer parameters from historical to future MFA system if needed, e.g. material splits of plastics stock."""
        pass

    def make_mfa(
        self,
        historical: bool = True,
        definition: Optional[RemindMFADefinition] = None,
        mfasystem_class: Optional[type[CommonMFASystem]] = None,
    ) -> CommonMFASystem:
        """Build an MFA system. `definition` and `mfasystem_class` default to the
        historical/future ones selected by `historical` when not given explicitly.

        A historical system gets the parameters restricted to historical years.
        """
        if definition is None:
            definition = self.definition_historical if historical else self.definition_future
        if mfasystem_class is None:
            mfasystem_class = self.HistoricalMFASystemCls if historical else self.FutureMFASystemCls
        parameters = (
            self._restrict_parameters_to_historical_time() if historical else self.parameters
        )

        processes = fd.make_processes(definition.processes)
        flows = fd.make_empty_flows(
            processes=processes,
            flow_definitions=definition.flows,
            dims=self.dims,
        )
        stocks = fd.make_empty_stocks(
            processes=processes,
            stock_definitions=definition.stocks,
            dims=self.dims,
        )
        trade_set = TradeSet.from_definitions(
            definitions=definition.trades,
            dims=self.dims,
        )

        return mfasystem_class(
            cfg=self.cfg,
            parameters=parameters,
            processes=processes,
            dims=self.dims,
            flows=flows,
            stocks=stocks,
            trade_set=trade_set,
        )

    def _restrict_parameters_to_historical_time(self) -> dict[str, fd.Parameter]:
        """The parameters, with those over time ``t`` restricted to historical time ``h``.

        Returns:
            dict[str, fd.Parameter]: A new dictionary. Parameters without a time dimension are
                the same objects as in `parameters`, the others are copies over ``h``.
        """
        historical_time = self.dims["h"]
        parameters = {}
        for name, parameter in self.parameters.items():
            if "t" in parameter.dims.letters:
                sliced = parameter[{"t": historical_time}]
                parameter = fd.Parameter(
                    dims=sliced.dims, values=sliced.values, name=parameter.name
                )
            parameters[name] = parameter
        return parameters

    def get_stock_end_use_split_limit(self):
        prm = self.parameters
        stock_end_use_split = (self.lifetime_limit() * prm["end_use_split_limit"]).get_shares_over(
            "u"
        )
        return stock_end_use_split

    def get_long_term_stock(self) -> fd.FlodymArray:
        saturation_level = self.scenario_parameters["saturation_level"]
        end_use_specific_sat_level = self.get_stock_end_use_split_limit() * saturation_level

        time_factor = self.calculate_time_factor()

        historical_stocks = self.historical_mfa.stocks["use"].stock
        normalized_historical_stock = historical_stocks / (
            end_use_specific_sat_level * time_factor[{"t": self.dims["h"]}]
        )

        self.stock_handler = StockExtrapolation(
            cfg=self.cfg.model_switches,
            historical_stocks=normalized_historical_stock,
            dims=self.dims,
            parameters=self.parameters,
            target_dim_letters="all",
            lifetime=self.parameters["lifetime_mean"],
        )
        self.stock_handler.extrapolate()

        # denormalize
        self.end_use_specific_sat_level = (
            end_use_specific_sat_level * time_factor
        )  # to be used in visualization of extrapolation functions
        long_term_stock = self.stock_handler.stocks * self.end_use_specific_sat_level

        return long_term_stock

    def calculate_time_factor(self):
        # add static time-dependent penetration curve if desired.
        if self.do_stock_extrapolation_with_time_factor:
            time_factor = fd.FlodymArray.full(dims=self.dims["t", "r", "u"], fill_value=1.0)
            time = np.array(self.dims["t"].items)
            lifetime = self.lifetime_limit()  # shape (u, r)
            h_base = self.time_factor_prms["horizontal_shift_base"]
            growth = self.time_factor_prms["growth_rate"]
            if h_base is None or growth is None:
                raise ValueError(
                    "time_factor_prms must be set with 'horizontal_shift_base' and 'growth_rate' when do_stock_extrapolation_with_time_factor is True."
                )
            for r in self.dims["r"].items:
                for u in self.dims["u"].items:
                    # the horizontal shift base is shifted by the lifetimes,
                    # so end use products with longer lifetimes reach saturation later
                    lt = lifetime[{"r": r, "u": u}].values.item()
                    prms = [1, h_base + lt, growth]
                    ExtrapolationClass = self.cfg.model_switches.stock_extrapolation_class
                    time_factor[{"r": r, "u": u}] = ExtrapolationClass.func(
                        ExtrapolationClass, time, prms
                    )
        else:
            time_factor = fd.FlodymArray.full(
                dims=fd.DimensionSet(dim_list=[self.dims["t"]]), fill_value=1
            )
        return time_factor

    def lifetime_limit(self):
        """Effective lifetime when saturation level is reached.
        Currently, this is just the last modelled lifetime, including the nurture and nature
        extension."""
        last_year = {"t": self.dims["t"].items[-1]}
        return (
            self.parameters["lifetime_mean"][last_year]
            * self.parameters["lifetime_factor_nurture"][last_year]
            * self.parameters["lifetime_factor_cohort"][last_year]
        )
