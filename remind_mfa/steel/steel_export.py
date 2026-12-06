from typing import TYPE_CHECKING, ClassVar, Optional

import flodym as fd
from pydantic import PrivateAttr

from remind_mfa.common.common_export import (
    CommonDataExporter,
    IamcVariable,
    RemindInputVariable,
)

if TYPE_CHECKING:
    from remind_mfa.steel.steel_model import SteelModel


class SteelDataExporter(CommonDataExporter):
    _model: Optional["SteelModel"] = PrivateAttr(default=None)

    _IAMC_RAW_PARAMETERS: ClassVar[dict[str, str]] = {
        "forming_yield": "-",
        "manufacturing_yield": "-",
        "recovery_rate": "-",
        "max_scrap_share": "-",
        "forming_loss_rate": "-",
        "manufacturing_losses": "-",
        "steel_production_loss_rate": "-",
        "end_use_split": "-",
        "end_use_split_limit": "-",
        "aggregate_manufacturing_yield": "-",
    }

    @staticmethod
    def _total_steel_production(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Total steel output after production and forming losses, before trade."""
        return mfa.flows["forming => steel_market"].sum_to(("t", "r"))

    @staticmethod
    def _secondary_steel_production(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Secondary steel output. For the moment, this is steel produced from scrap in the EAF."""
        return mfa.flows["steel_production_scrap_based => forming"].sum_to(("t", "r"))

    @staticmethod
    def _eol_scrap_potential(mfa: fd.MFASystem) -> fd.FlodymArray:
        """End-of-life scrap available before collection and trade."""
        return mfa.stocks["use"].outflow.sum_to(("t", "r", "u"))

    @staticmethod
    def _steel_demand(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Demand for intermediate steel products."""
        return mfa.flows["steel_market => manufacturing"].sum_to(("t", "r"))

    @staticmethod
    def _scrap_used_in_production(mfa: fd.MFASystem) -> fd.FlodymArray:
        """All scrap used in steelmaking: old scrap after trade plus home and new scrap."""
        return mfa.flows["scrap_pool => steel_production_scrap_based"].sum_to(("t", "r"))

    @staticmethod
    def _excess_scrap(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Scrap not used in further production."""
        return mfa.flows["scrap_pool => excess_scrap"].sum_to(("t", "r"))

    @staticmethod
    def _eol_scrap_pre_trade(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Recovered end-of-life scrap before scrap trade, per end use."""
        return mfa.flows["eol_management => scrap_market"].sum_to(("t", "r", "u"))

    @staticmethod
    def _eol_scrap_post_trade(mfa: fd.MFASystem) -> fd.FlodymArray:
        """End-of-life scrap after scrap trade, entering the scrap pool."""
        return mfa.flows["scrap_market => scrap_pool"].sum_to(("t", "r"))

    @staticmethod
    def _total_available_scrap(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Home and new scrap, plus old scrap after collection and trade, but before the model diverts any surplus to excess scrap."""
        return (
            mfa.flows["forming => scrap_pool"]
            + mfa.flows["manufacturing => scrap_pool"]
            + mfa.flows["scrap_market => scrap_pool"]
        )

    @staticmethod
    def _max_scrap_share(mfa: fd.MFASystem) -> fd.FlodymArray:
        """Maximal possible share of scrap in the metallic input to steel production.

        With the total metallic input ``scrap input + extraction => steel_production_ore_based`` of both
        production routes::

            scrap input <= steel_max_scrap_share * total metallic input

        with equality up to the last historical year.
        """
        return mfa.parameters["max_scrap_share"].cast_to(mfa.dims["t", "r"])

    def get_mrindustry_variables(self) -> list[RemindInputVariable]:
        return [
            RemindInputVariable(
                name="steel_production_total",
                calculation_function=SteelDataExporter._total_steel_production,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_production_secondary",
                calculation_function=SteelDataExporter._secondary_steel_production,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_scrap",
                calculation_function=SteelDataExporter._total_available_scrap,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_max_scrap_share",
                calculation_function=SteelDataExporter._max_scrap_share,
                unit="-",
            ),
        ]

    def get_atlas_variables(self) -> list[RemindInputVariable]:
        return [
            RemindInputVariable(
                name="steel_demand",
                calculation_function=SteelDataExporter._steel_demand,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_scrap_production",
                calculation_function=SteelDataExporter._scrap_used_in_production,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_scrap_excess",
                calculation_function=SteelDataExporter._excess_scrap,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_scrap_eol_pre_trade",
                calculation_function=SteelDataExporter._eol_scrap_pre_trade,
                unit="t/yr",
            ),
            RemindInputVariable(
                name="steel_scrap_eol_post_trade",
                calculation_function=SteelDataExporter._eol_scrap_post_trade,
                unit="t/yr",
            ),
        ]

    def iamc_variables(self) -> list[IamcVariable]:
        return [
            IamcVariable(
                variable_name="Production|Iron and Steel|Steel",  # PRISMA nomenclature
                calculation_function=SteelDataExporter._total_steel_production,
                unit="t/yr",
            ),
            IamcVariable(
                variable_name="Material Demand|Iron and Steel|Steel",  # PRISMA nomenclature
                calculation_function=lambda mfa: (
                    mfa.flows["manufacturing => manufactured_products_market"]
                    / mfa.parameters["manufacturing_yield"]
                ).sum_to(("t", "r", "u")),
                unit="t/yr",
                split_dims=["End Use"],
            ),
            IamcVariable(
                variable_name="Material Stock|Iron and Steel|Steel",  # PRISMA nomenclature
                calculation_function=lambda mfa: mfa.stocks["use"].stock.sum_to(("t", "r", "u")),
                unit="t",
                split_dims=["End Use"],
            ),
            IamcVariable(
                variable_name="Scrap|Iron and Steel|Steel",  # PRISMA nomenclature
                calculation_function=SteelDataExporter._eol_scrap_potential,
                unit="t/yr",
                split_dims=["End Use"],
            ),
        ]
