from functools import cached_property
from typing import TYPE_CHECKING

import numpy as np
import flodym as fd

from remind_mfa.common.data_blending import blend
from remind_mfa.steel.steel_export import SteelDataExporter
from remind_mfa.steel.steel_mfa_system_future import SteelMFASystem
from remind_mfa.steel.steel_mfa_system_historical import SteelMFASystemHistorical
from remind_mfa.steel.steel_definition import get_steel_definition
from remind_mfa.steel.steel_config import SteelCfg
from remind_mfa.steel.steel_mappings import SteelDisplayNames, SteelEndUseSectors
from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.common_model import CommonModel
from remind_mfa.steel.steel_definition import scenario_parameters as steel_scn_prm_def

if TYPE_CHECKING:
    from remind_mfa.steel.steel_visualization import SteelVisualizer


class SteelModel(CommonModel[SteelCfg]):

    ConfigCls = SteelCfg
    DataExporterCls = SteelDataExporter
    DisplayNamesCls = SteelDisplayNames
    EndUseSectorsCls = SteelEndUseSectors
    HistoricalMFASystemCls = SteelMFASystemHistorical
    FutureMFASystemCls = SteelMFASystem
    get_definition = staticmethod(get_steel_definition)
    custom_scn_prm_def = steel_scn_prm_def
    end_use_split_gdppc_limit = 60000.0
    """GDP per capita (USD 2017 PPP) at which future end-use splits reach the high-income split."""

    @cached_property
    def visualizer(self) -> SteelVisualizer:
        from remind_mfa.steel.steel_visualization import SteelVisualizer

        return SteelVisualizer(cfg=self.cfg.visualization, display_names=self.display_names)

    def _run(self):
        super()._run()
        assert isinstance(self.future_mfa, SteelMFASystem)
        assert isinstance(self.historical_mfa, SteelMFASystemHistorical)
        self.future_mfa.check_historical_scrap_flows(self.historical_mfa)

    def transfer_historical_parameters(self):
        """Set the historical values of ``max_scrap_share`` to the scrap share of the historical
        MFA system (see `SteelMFASystemHistorical.scrap_share`).

        The scenario extrapolation blends from them to the scenario target.
        """
        assert isinstance(self.historical_mfa, SteelMFASystemHistorical)
        self.parameters["max_scrap_share"] = self.historical_mfa.scrap_share()

    def modify_parameters(self):
        """Manual changes to parameters in order to match historical scrap consumption."""

        lifetime_calibration_factor = blend(
            target_dims=self.dims["t",],
            y_lower=0.9,
            y_upper=1.1,
            x="t",
            x_lower=1970,
            x_upper=2020,
            type="linear",
        )
        add_assumption_doc(
            type="ad-hoc fix",
            name="overall lifetime factor",
            description=(
                "Time-dependent factor multiplied to all lifetime means and standard deviations to match "
                "historical scrap consumption. Standard deviation gets an additional increase "
                "of 1.5 to smooth out unrealistic dips after rapid stock build-up"
            ),
        )
        lifetime_calibration_prm = fd.Parameter(dims=self.dims["t",])
        lifetime_calibration_prm[...] = lifetime_calibration_factor
        self.parameters["lifetime_calibration_factor"] = lifetime_calibration_prm

        self.parameters["lifetime_mean"] = fd.Parameter(
            dims=self.dims["t", "r", "u"],
            values=(
                self.parameters["lifetime_calibration_factor"] * self.parameters["lifetime_mean"]
            )
            .cast_to(self.dims["t", "r", "u"])
            .values,
        )
        self.parameters["lifetime_std"] = fd.Parameter(
            dims=self.dims["t", "r", "u"],
            values=(
                self.parameters["lifetime_calibration_factor"] * self.parameters["lifetime_std"]
            )
            .cast_to(self.dims["t", "r", "u"])
            .values
            * 1.5,
        )

        self.set_hibernation_share(0.3, dim_letter="u", items=["Buildings", "Infrastructure"])

        add_assumption_doc(
            type="ad-hoc fix",
            name="GDP-dependent recovery factor",
            description=(
                "The ratio of recovered to unrecovered end-of-life steel is multiplied by a factor "
                "rising from 0.5 at a GDP per capita of 1000 to 1 at 60000, to account for lower "
                "collection in poorer regions."
            ),
        )
        recovery_factor = blend(
            target_dims=self.dims["t", "r"],
            y_lower=0.5,
            y_upper=1.0,
            x=self.parameters["gdppc"],
            x_lower=1000,
            x_upper=60000,
        )
        recovery_odds = (
            recovery_factor
            * self.parameters["recovery_rate"]
            / (1 - self.parameters["recovery_rate"])
        )
        self.parameters["recovery_rate"] = fd.Parameter(
            dims=self.dims["t", "r", "u"],
            values=(recovery_odds / (1 + recovery_odds)).cast_to(self.dims["t", "r", "u"]).values,
        )

        add_assumption_doc(
            type="ad-hoc fix",
            name="scrap rate factor",
            description=(
                "Time-dependent factor multiplied to forming and manufacturing losses to match "
                "historical scrap consumption."
            ),
        )
        scrap_rate_factor = blend(
            target_dims=self.dims["t",],
            y_lower=1.4,
            y_upper=0.8,
            x="t",
            x_lower=1970,
            x_upper=2020,
            type="linear",
        )
        self.parameters["forming_yield"] = fd.Parameter(
            dims=self.dims["t",],
            values=(
                1 - scrap_rate_factor * (1 - self.parameters["forming_yield"].values.mean())
            ).values,
        )
        self.parameters["manufacturing_yield"] = fd.Parameter(
            dims=self.dims["t", "u"],
            values=(1 - scrap_rate_factor * (1 - self.parameters["manufacturing_yield"])).values,
        )
        add_assumption_doc(
            type="ad-hoc fix",
            name="products end-use share factor",
            description=(
                "The Products share in the historical end-use split and in the high-income limit "
                "is multiplied by 1.5 and the split renormalised, to match historical scrap "
                "consumption."
            ),
        )
        for name in ("end_use_split", "end_use_split_limit"):
            self.parameters[name]["Products"] *= 1.5
            self.parameters[name][...] = self.parameters[name].get_shares_over("u")

        add_assumption_doc(
            type="ad-hoc fix",
            name="GDP-dependent manufacturing losses",
            description=(
                "Share of manufacturing scrap that is lost instead of recycled as new scrap. "
                "Decreases from 0.3 at a GDP per capita of 1000 to 0.05 at 60000."
            ),
        )
        self.parameters["manufacturing_losses"] = fd.Parameter(
            dims=self.dims["t", "r"],
            values=blend(
                target_dims=self.dims["t", "r"],
                y_lower=0.3,
                y_upper=0.05,
                x=self.parameters["gdppc"],
                x_lower=1000,
                x_upper=60000,
            ).values,
        )

        add_assumption_doc(
            type="ad-hoc fix",
            name="GDP-dependent forming loss factor",
            description=(
                "Factor multiplied to the forming loss rate. "
                "Decreases from 4 at a GDP per capita of 1000 to 1 at 60000."
            ),
        )
        forming_loss_factor = blend(
            target_dims=self.dims["t", "r"],
            y_lower=2.5,
            y_upper=1.0,
            x=self.parameters["gdppc"],
            x_lower=1000,
            x_upper=60000,
        )
        self.parameters["forming_loss_rate"] = fd.Parameter(
            dims=self.dims["t", "r"],
            values=(forming_loss_factor * self.parameters["forming_loss_rate"]).values,
        )

        self.calc_end_use_split()
        self.parameters["aggregate_manufacturing_yield"] = fd.Parameter(dims=self.dims["t", "r"])
        self.parameters["aggregate_manufacturing_yield"][...] = (
            self.parameters["manufacturing_yield"] * self.parameters["end_use_split"]
        ).sum_over("u")

    def calc_end_use_split(self):
        """Extend the historical end-use split (h, r, u) to (t, r, u).

        After the last historical year, each region converges from its own split to the common
        high-income split ``end_use_split_limit``, linearly in log GDP per capita, and reaches it
        at ``end_use_split_gdppc_limit``. Regions already above this GDP per capita in the last
        historical year keep their own split.
        """
        prm = self.parameters
        last_historical_year = self.dims["h"].items[-1]
        split_last = prm["end_use_split"][{"h": last_historical_year}]

        add_assumption_doc(
            type="model assumption",
            name="end-use split convergence",
            value=self.end_use_split_gdppc_limit,
            description=(
                "Future end-use splits converge from the regional split of the last historical "
                "year to the high-income split, linearly in log GDP per capita, reaching it at "
                "the given GDP per capita. Regions above it keep their own split. The value "
                "equals the GDP per capita at which the high-income split is evaluated in the "
                "fit of the input data."
            ),
        )
        gdppc = prm["gdppc"].cast_to(self.dims["t", "r"]).values
        log_gdppc = np.log(np.maximum(gdppc, 1e-9))
        i_last = self.dims["t"].items.index(last_historical_year)
        log_gdppc_last = log_gdppc[i_last, :]
        gap = np.log(self.end_use_split_gdppc_limit) - log_gdppc_last
        has_gap = gap > 0
        weight_values = np.where(
            has_gap,
            np.clip((log_gdppc - log_gdppc_last) / np.where(has_gap, gap, 1.0), 0.0, 1.0),
            0.0,
        )
        weight = fd.FlodymArray(dims=self.dims["t", "r"], values=weight_values)

        end_use_split = fd.Parameter(dims=self.dims["t", "r", "u"], name="end_use_split")
        # written as products only, since flodym addition keeps only the shared dimensions
        end_use_split[...] = (1.0 - weight) * split_last + weight * prm["end_use_split_limit"]
        end_use_split[{"t": self.dims["h"]}] = prm["end_use_split"]
        prm["end_use_split"] = end_use_split
