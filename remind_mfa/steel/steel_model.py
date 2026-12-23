from functools import cached_property
from typing import TYPE_CHECKING

import numpy as np
import flodym as fd
import logging

from remind_mfa.common.common_definition import EU_MFA_REGION
from remind_mfa.common.data_blending import blend
from remind_mfa.steel.steel_export import SteelDataExporter
from remind_mfa.steel.steel_mfa_system_future import SteelMFASystem
from remind_mfa.steel.steel_mfa_system_historical import SteelMFASystemHistorical
from remind_mfa.steel.steel_definition import get_steel_definition
from remind_mfa.steel.steel_config import SteelCfg
from remind_mfa.steel.steel_mappings import SteelDisplayNames
from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.common_model import CommonModel
from remind_mfa.steel.steel_definition import scenario_parameters as steel_scn_prm_def

if TYPE_CHECKING:
    from remind_mfa.steel.steel_visualization import SteelVisualizer


class SteelModel(CommonModel[SteelCfg]):

    ConfigCls = SteelCfg
    DataExporterCls = SteelDataExporter
    DisplayNamesCls = SteelDisplayNames
    HistoricalMFASystemCls = SteelMFASystemHistorical
    FutureMFASystemCls = SteelMFASystem
    get_definition = staticmethod(get_steel_definition)
    custom_scn_prm_def = steel_scn_prm_def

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

        self.set_hibernation_share(0.3, dim_letter="u", items=["Construction"])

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
        self.parameters["end_use_split_high_inco"]["Products"] *= 1.5
        self.parameters["end_use_split_high_inco"][...] = self.parameters[
            "end_use_split_high_inco"
        ].get_shares_over("u")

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

    def calc_end_use_split(self) -> fd.FlodymArray:
        """Blend over GDP per capita between typical end-use splits for low and high GDP per capita regions."""
        target_dims = self.dims["t", "r", "u"]
        self.parameters["end_use_split"] = fd.Parameter(dims=target_dims, name="end_use_split")
        end_use_split_1 = fd.Parameter(dims=target_dims)
        end_use_split_2 = fd.Parameter(dims=target_dims)
        log_gdppc = (
            self.parameters["gdppc"]
            .maximum(self.parameters["end_use_split_gdppc_low"])
            .apply(np.log)
        )
        log_gdppc_low = self.parameters["end_use_split_gdppc_low"].apply(np.log)
        log_gdppc_high = self.parameters["end_use_split_gdppc_high"].apply(np.log)
        add_assumption_doc(
            type="expert guess",
            name="medium end-use split",
            description=(
                "Demand end-use split for medium GDP per capita, to account for higher construction "
                "share in medium GDP. Roughly based on given source, but adapted."
            ),
            source="https://steel.gov.in/sites/default/files/2025-03/GSI%20Report.pdf",
        )
        log_gddpc_medium = (log_gdppc_low + log_gdppc_high) / 2

        end_use_split_1[...] = blend(
            target_dims=target_dims,
            y_lower=self.parameters["end_use_split_low_inco"],
            y_upper=self.parameters["end_use_split_medium_inco"],
            x=log_gdppc,
            x_lower=log_gdppc_low,
            x_upper=log_gddpc_medium,
            type="poly_mix",
        )

        end_use_split_2[...] = blend(
            target_dims=target_dims,
            y_lower=self.parameters["end_use_split_medium_inco"],
            y_upper=self.parameters["end_use_split_high_inco"],
            x=log_gdppc,
            x_lower=log_gddpc_medium,
            x_upper=log_gdppc_high,
            type="poly_mix",
        )
        # copy/rename for use in common model
        self.parameters["end_use_split_limit"] = self.parameters["end_use_split_high_inco"]

        mask = log_gdppc.cast_values_to(target_dims) < log_gddpc_medium.cast_values_to(target_dims)
        self.parameters["end_use_split"].values = np.where(
            mask, end_use_split_1.values, end_use_split_2.values
        )
        return

    def compute_transience_parameters(self):
        logging.warning(
            f"TRANSIENCE mode is on. Recovery rate for EUR region is computed from EU-MFA. "
        )
        self.parameters["stock_outflow_EU-MFA"] = fd.Parameter(
            dims=self.dims["v", "f"],
            values=(self.parameters["collected_eol_EU-MFA"] + self.parameters["lost_eol_EU-MFA"])[
                {"r": EU_MFA_REGION}
            ].values,
        )
        self.parameters["collection_rate_EU-MFA"] = fd.Parameter(
            dims=self.dims["v", "f"],
            values=(
                self.parameters["collected_eol_EU-MFA"][{"r": EU_MFA_REGION}]
                / self.parameters["stock_outflow_EU-MFA"]
            ).values,
        )
        self.parameters["recovery_rate_EU-MFA"] = fd.Parameter(
            dims=self.dims["v",],
            values=(
                self.parameters["available_scrap_EU-MFA"][{"r": EU_MFA_REGION}]
                / self.parameters["collected_eol_EU-MFA"][{"r": EU_MFA_REGION}].sum_to("v")
            ).values,
        )
        self.parameters["recovery_rate"] = fd.Parameter(
            name="recovery_rate",
            dims=self.dims["t", "r", "u"],
            values=self.parameters["recovery_rate"].cast_to(self.dims["t", "r", "u"]).values,
        )
        self.parameters["recovery_rate"][
            {"r": EU_MFA_REGION, "t": self.dims["v"], "u": self.dims["f"]}
        ] = (self.parameters["recovery_rate_EU-MFA"] * self.parameters["collection_rate_EU-MFA"])
