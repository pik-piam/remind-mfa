import logging
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING
import numpy as np
import flodym as fd

from remind_mfa.cement.cement_config import CementCfg
from remind_mfa.cement.cement_bottom_up_definition import bottom_up_scenario_parameters
from remind_mfa.cement.cement_definition import get_cement_definition
from remind_mfa.cement.cement_mfa_system_bottom_up import (
    StockDrivenBottomUpCementMFASystem as BU,
    expand_common_to_bu,
    extend_end_use_intensive,
)
from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.data_blending import blend, blend_regional_with_global_mean
from remind_mfa.cement.cement_mfa_system_historical import InflowDrivenHistoricalCementMFASystem
from remind_mfa.cement.cement_mfa_system_future import StockDrivenCementMFASystem
from remind_mfa.cement.cement_mappings import CementDisplayNames
from remind_mfa.cement.cement_export import CementDataExporter
from remind_mfa.common.common_model import CommonModel
from remind_mfa.common.common_mfa_system import CommonMFASystem
from remind_mfa.cement.cement_definition import scenario_parameters as cement_scn_prm_def
from remind_mfa.cement.cement_parameter_reconciliation import CementParameterReconciliation
from remind_mfa.cement.reconciliation_cache import ReconciliationCache

if TYPE_CHECKING:
    from remind_mfa.cement.cement_visualization import CementVisualizer


def converge_lifetime_factor(
    lifetime_current: fd.Parameter,
    lifetime_ref: fd.FlodymArray,
    factor: fd.FlodymArray,
    exponent: float,
) -> fd.FlodymArray:
    """Lifetime extension factor that lets lifetimes converge towards a reference lifetime.

    The new lifetime is max(lifetime_current, factor * lifetime_ref - gap / factor ** exponent),
    with gap = lifetime_ref - lifetime_current. A lifetime equal to the reference is extended by
    `factor`, and the absolute gap of all other lifetimes to it shrinks by 1 / factor ** exponent.
    For factor >= 1, the new lifetime increases monotonically with the current lifetime and is
    never below it. A factor of 1 leaves lifetimes unchanged.
    Plain english: lifetimes below reference receive a larger multiplier than factor,
    lifetimes above reference a smaller one until they just remain at their value.

    Args:
        lifetime_current (fd.Parameter): Current lifetime.
        lifetime_ref (fd.FlodymArray): Reference lifetime to converge towards.
        factor (fd.FlodymArray): Lifetime extension factor at the reference lifetime. Its
            dimensions must contain those of `lifetime_current` and `lifetime_ref`.
        exponent (float): Exponent n of the gap shrinkage 1 / factor ** n.

    Returns:
        fd.Parameter: Ratio of the new to the current lifetime, with the dimensions of `factor`.
    """
    lifetime_current = lifetime_current.cast_to(factor.dims)
    lifetime_ref = lifetime_ref.cast_to(factor.dims)
    lifetime_new = factor * lifetime_ref - (lifetime_ref - lifetime_current) / factor**exponent
    lifetime_factor = lifetime_new.maximum(lifetime_current) / lifetime_current
    return lifetime_factor.to_class(fd.Parameter)


class CementModel(CommonModel[CementCfg]):

    ConfigCls = CementCfg
    DataExporterCls = CementDataExporter
    DisplayNamesCls = CementDisplayNames
    HistoricalMFASystemCls = InflowDrivenHistoricalCementMFASystem
    FutureMFASystemCls = StockDrivenCementMFASystem
    BottomUpMFASystemCls = BU
    custom_scn_prm_def = cement_scn_prm_def
    get_definition = staticmethod(get_cement_definition)

    @cached_property
    def visualizer(self) -> CementVisualizer:
        from remind_mfa.cement.cement_visualization import CementVisualizer

        return CementVisualizer(cfg=self.cfg.visualization, display_names=self.display_names)

    @property
    def bottom_up_active(self) -> bool:
        """Whether the bottom-up module is active, which is only used for parameter reconciliation."""
        return self.cfg.model_switches.parameter_reconciliation

    def get_scenario_parameter_definitions(self) -> list:
        definitions = super().get_scenario_parameter_definitions()
        if self.bottom_up_active:
            definitions = definitions + bottom_up_scenario_parameters
        return definitions

    def scenario_parameter_doc_groups(self) -> dict[str, list]:
        return super().scenario_parameter_doc_groups() | {
            f"{self.name.capitalize()} (bottom-up module)": bottom_up_scenario_parameters
        }

    def get_inactive_scenario_parameter_names(self) -> set[str]:
        if self.bottom_up_active:
            return set()
        return {definition.name for definition in bottom_up_scenario_parameters}

    def modify_parameters(self):
        self.set_hibernation_share(0.3)

        # development weight for gdp-dependent parameters/scenarios
        self.parameters["development_weight"] = self.calc_development_weight()

    def calc_development_weight(self) -> fd.Parameter:
        """Development weight per region from GDP per capita at the last historical year:
        Blends log(GDP per capita) from 1 at low GDP to 0 at high GDP, with the transition range
        defined by the scenario parameters `development_gdppc_low` and `development_gdppc_high`."""
        gdppc = self.parameters["gdppc"][{"t": self.dims["h"].items[-1]}]
        weight = fd.Parameter(dims=gdppc.dims, name="development_weight")
        weight[...] = blend(
            target_dims=gdppc.dims,
            y_lower=1.0,
            y_upper=0.0,
            x=gdppc.apply(np.log),
            x_lower=np.log(self.scenario_parameters["development_gdppc_low"]),
            x_upper=np.log(self.scenario_parameters["development_gdppc_high"]),
            type="poly_mix",
        )
        return weight

    def set_structure_share(
        self,
        structure_split: fd.Parameter,
        structure: str,
        new_share: fd.FlodymArray | float,
    ) -> fd.Parameter:
        """Set the share of one structure type and rescale the others proportionally.

        Args:
            structure_split: Split over the structure dimension, summing to one.
            structure: Item of the structure dimension whose share is set.
            new_share: New share of `structure`.

        Returns:
            Structure split with the new share, still summing to one.
        """
        old_share = structure_split[{"s": structure}]
        # scaling of the other shares, which absorb the change of the set share
        others_scaling = (1.0 - new_share) / (1.0 - old_share).maximum(1e-9)

        adjusted_split = fd.Parameter(dims=structure_split.dims, name=structure_split.name)
        adjusted_split[...] = structure_split * others_scaling
        adjusted_split[{"s": structure}] = new_share
        return adjusted_split

    def calculate_derived_parameters(self):

        # split at saturation: the (reconciled) split of the last historical year, blended with
        # its GDP-weighted global mean by the development weight (low-GDP regions converge to the
        # global mean, high-GDP regions keep their own split)
        prm = self.parameters
        last_historical_year = self.dims["h"].items[-1]
        gdp = (
            prm["gdppc"][{"t": last_historical_year}]
            * prm["population"][{"t": last_historical_year}]
        )
        prm["end_use_split_limit"] = blend_regional_with_global_mean(
            regional_values=prm["end_use_split"][{"h": last_historical_year}],
            mean_weights=gdp,
            global_share=prm["development_weight"],
            name="end_use_split_limit",
        )

        # construct lifetime std from (reconciled) mean and relative std
        lifetime_std = fd.Parameter(dims=prm["lifetime_mean"].dims, name="lifetime_std")
        lifetime_std[...] = prm["lifetime_mean"] * prm["lifetime_rel_std"]
        prm["lifetime_std"] = lifetime_std

        if self.bottom_up_active:
            self.calculate_bottom_up_scenario_parameters()

    def calculate_bottom_up_scenario_parameters(self):

        # derive mean residential type and structure splits from global weighted average
        prm = self.parameters
        floorspace = BU.calc_total_floorspace(prm)[{"t": self.dims["h"].items[-1]}]

        # residential type split target
        res_floorspace = floorspace[{"c": "Residential"}]
        prm["residential_type_split_mean"] = blend_regional_with_global_mean(
            regional_values=prm["residential_type_split"],
            mean_weights=res_floorspace,
            global_share=prm["development_weight"],
            name="residential_type_split_mean",
        )

        # structure split target: global weighted mean without other structures,
        # with a floor on the timber share
        bu_floorspace = expand_common_to_bu(floorspace, prm)
        structure_split_mean = blend_regional_with_global_mean(
            regional_values=prm["structure_split"],
            mean_weights=bu_floorspace,
            global_share=prm["development_weight"],
            name="structure_split_mean",
        )
        prm["structure_split_mean"] = self.set_structure_share(
            structure_split_mean, "Other Structure", 0.0
        )
        add_assumption_doc(
            type="model switch",
            name="No other structure type in target",
            value="0",
            description=(
                "The structure split converges to a target without the other structure type "
                "(earth, metal except steel, informal and other materials). Its share is "
                "redistributed to the remaining structure types proportionally."
            ),
        )

        timber = prm["structure_split_mean"][{"s": "Timber Structure"}]
        floor = self.scenario_parameters["min_timber_share"].cast_to(timber.dims)
        prm["structure_split_target"] = self.set_structure_share(
            prm["structure_split_mean"], "Timber Structure", timber.maximum(floor)
        )
        add_assumption_doc(
            type="model switch",
            name="Minimum timber share of buildings",
            value=str(np.unique(floor.values)),
            description=(
                "The structure split converges to a target in which the timber share is at "
                "least the scenario value given here. Regions above it keep their share. The "
                "added timber share is taken from the other structure types proportionally."
            ),
        )

    def get_lifetime_factor_cohort(self) -> fd.Parameter:
        """Lifetime extension factor by age-cohort (nature), derived from the scenario parameter
        `lifetime_factor_nature`.

        Lifetimes of new age-cohorts converge to the GDP-weighted regional mean lifetime of the
        last historical year (see `converge_lifetime_factor`).
        """
        lifetime_convergence_exponent = 3
        factor = self.parameters["lifetime_factor_nature"]
        last_historical = {"t": self.dims["h"].items[-1]}

        # calculate gdp-weighted global lifetime average
        lifetime_current = self.parameters["lifetime_mean"][last_historical]
        gdp = (
            self.parameters["gdppc"][last_historical]
            * self.parameters["population"][last_historical]
        )
        lifetime_ref = (lifetime_current * gdp).sum_over("r") / gdp.sum_over("r")

        add_assumption_doc(
            type="model switch",
            name="Lifetime convergence of new age-cohorts",
            value=lifetime_convergence_exponent,
            description=(
                "New age-cohorts (nature) of a region at the GDP-weighted regional mean lifetime "
                "of the last historical year are extended by 'lifetime_factor_nature'. The gap of "
                "other regions to this reference lifetime shrinks by the factor "
                "1 / lifetime_factor_nature ** n, with n = 3. Lifetimes are never reduced."
            ),
        )
        return converge_lifetime_factor(
            lifetime_current, lifetime_ref, factor, lifetime_convergence_exponent
        )

    def run(self):
        reconcile = self.cfg.model_switches.parameter_reconciliation
        super().run(future=not reconcile)

        if reconcile:
            self.run_with_reconciliation()

    def make_empty_systems(self) -> dict[str, CommonMFASystem]:
        """Build the MFA systems with empty flows and stocks, including the bottom-up system
        if parameter reconciliation is enabled."""
        systems = super().make_empty_systems()
        if self.cfg.model_switches.parameter_reconciliation:
            systems["bottom_up"] = self.make_mfa(
                historical=False,
                definition=self.get_definition(self.cfg, historical=False, bottom_up=True),
                mfasystem_class=self.BottomUpMFASystemCls,
            )
        return systems

    def computed_systems(self) -> dict[str, CommonMFASystem]:
        """Return the computed MFA systems. With parameter reconciliation, these are the
        reconciled ones, and `future` is the top-down system (`future_mfa` is the bottom-up one),
        so that the names and structures match `make_empty_systems`."""
        if not self.cfg.model_switches.parameter_reconciliation:
            return super().computed_systems()
        return {
            "historical": self.td_hist_mfa_reconciled,
            "future": self.td_mfa_reconciled,
            "bottom_up": self.bu_mfa_reconciled,
        }

    def make_bottom_up_mfa(self) -> BU:
        """Construct the future bottom-up MFA.

        Intensive end-use-resolved parameters (`intensive_end_use_prms`) are broadcasted to the
        extended-end-use dimension for the bottom-up MFA.
        """
        intensive_end_use_prms = (
            "lifetime_mean",
            "lifetime_std",
            "lifetime_factor_nurture",
            "lifetime_factor_cohort",
        )
        bu_mfa = self.make_mfa(
            historical=False,
            definition=self.get_definition(self.cfg, historical=False, bottom_up=True),
            mfasystem_class=self.BottomUpMFASystemCls,
        )
        bu_mfa.parameters = {
            **bu_mfa.parameters,
            **{
                name: extend_end_use_intensive(self.parameters[name], self.dims["e"])
                for name in intensive_end_use_prms
            },
        }
        return bu_mfa

    def run_with_reconciliation(self):
        """Run the full reconciled model pipeline, producing both top-down and bottom-up MFAs.

        Called by `run()` when `parameter_reconciliation` is enabled, after the base run has
        computed the historical MFA only. Runs a parameter reconciliation loop that aligns
        historical top-down and bottom-up stocks, then propagates reconciled parameters into the
        future projection.

        Saves the full set of MFAs as attributes:
        - `td_hist_mfa_reconciled`: Reconciled historical top-down MFA.
        - `td_mfa_reconciled`: Reconciled future top-down MFA.
        - `bu_mfa_reconciled`: Reconciled future bottom-up MFA.
        - `combined_mfa`: Future MFA combining reconciled bottom-up where available and top-down as fallback (if enabled in config).

        """

        # reconcile parameters, then re-derive dependent parameters from the result
        self.parameters = self.historical_parameters
        self.reconcile_parameters()
        self.calculate_derived_parameters()

        # compute reconciled historical top-down mfa
        self.td_hist_mfa_reconciled = self.make_mfa(historical=True)
        self.td_hist_mfa_reconciled.compute()
        self.td_hist_mfa_reconciled.clear_recomputable_caches()

        # save reconciled top-down historical mfa for reconciled stock extrapolation
        self.historical_mfa = self.td_hist_mfa_reconciled

        # apply scenarios to parameters for future mfa (as in common model)
        self.extrapolate_parameters()

        # compute reconciled future top-down mfa
        self.td_stock_reconciled = self.get_long_term_stock()
        self.td_mfa_reconciled = self.make_mfa(historical=False)
        self.td_mfa_reconciled.compute(
            self.td_stock_reconciled, self.td_hist_mfa_reconciled.trade_set
        )
        self.td_mfa_reconciled.clear_recomputable_caches()

        # compute reconciled future bottom-up mfa
        self.bu_mfa_reconciled = self.make_bottom_up_mfa()
        self.bu_mfa_reconciled.compute(
            self.td_mfa_reconciled.stocks["use"], self.td_hist_mfa_reconciled.trade_set
        )
        self.bu_mfa_reconciled.clear_recomputable_caches()

        # overwrite future_mfa with update
        self.future_mfa = self.bu_mfa_reconciled

    def reconcile_parameters(
        self,
        max_iter: int = 50,
        tol_r: float = 1e-3,
        tol_step: float = 5e-2,
    ):
        """Reconcile parameters between top-down and bottom-up stocks.

        The result is taken from the cache in `<export.path>/cache/` if possible (see
        `ReconciliationCache`). Otherwise, it is computed and saved to the cache.

        Args:
            max_iter: Maximum number of correction iterations.
            tol_r: Convergence tolerance of the mismatch max |log(td/bu)|.
            tol_step: Convergence tolerance of the largest log-step of the corrections.
        """
        ref_mfa = self.make_mfa(historical=True)
        # The reconciliation also needs the bottom-up parameters over the full time (e.g.
        # floorspace), and returns the corrected parameters as the new model parameters.
        ref_mfa.parameters = self.parameters
        ref_mfa.trade_set = (
            self.historical_mfa.trade_set
        )  # trade is not altered during reconciliation, so we can just take it from the already computed historical MFA

        # always created (also when using the cache), as it applies and checks the cached result
        self.parameter_reconciliation = CementParameterReconciliation(
            ref_mfa=ref_mfa,
            output_dims_are_independent=True,
        )

        settings = {"max_iter": max_iter, "tol_r": tol_r, "tol_step": tol_step}
        cache = ReconciliationCache(
            cache_dir=Path(self.cfg.export.path) / "cache",
            region_mapping=self.cfg.input.region_mapping,
            ref_mfa=ref_mfa,
            settings={**settings, "output_dims_are_independent": True},
        )
        force_use_cache = self.cfg.model_switches.force_use_reconciliation_cache
        if cache.load(self.parameter_reconciliation, force_use=force_use_cache):
            self.parameters = self.parameter_reconciliation.output_prms
            return

        logging.info(
            f"Starting parameter reconciliation (max_iter={max_iter}, tol_r={tol_r}, "
            f"tol_step={tol_step})..."
        )
        self.parameters = self.parameter_reconciliation.correct_parameters(**settings)
        cache.save(self.parameter_reconciliation)
