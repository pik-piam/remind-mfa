from typing import List, Optional

from pydantic import field_validator, model_validator
import flodym as fd

from remind_mfa.common.data_blending import BLEND_TYPES
from remind_mfa.common.helpers import (
    ModelNames,
    RemindMFABaseModel,
)
from remind_mfa.common.common_config import CommonCfg
from remind_mfa.common.trade import TradeDefinition

EU_MFA_REGION = "EUR"
"""Region of the model's Region dimension that the TRANSIENCE EU-MFA data is mapped to.

EU-MFA delivers steel for EU27+1 and plastics for EU27+3. ``scripts/map_EU-MFA_flows.py`` brings
both onto this region: steel by renaming (EU27+1 is EU28, i.e. the h12 EUR region) and plastics by
a population-weighted conversion, since EU27+3 is EU28 plus CHE and NOR. If no ATLAS-Trade coupling
is used, the plastics model can also run in EU27+3 resolution."""


class RemindMFAParameterDefinition(fd.ParameterDefinition):

    description: Optional[str] = None
    """Description of the parameter."""
    scenario_folder: Optional[str] = None
    """If set, the parameter file is read from ``input_data/<scenario_folder>/<scenario>/``
    instead of the shared ``input_data/`` directory, where ``<scenario>`` comes from
    ``cfg.transience.transience_scenario``. Use this for parameters that differ between transience scenarios."""


class RemindMFADefinition(fd.MFADefinition):
    """All the information needed to define an MFA system, compiled of lists of definition objects."""

    trades: List[TradeDefinition] = []
    # flodym declares this as list[ParameterDefinition], so narrowing it is an unsound override
    parameters: List[RemindMFAParameterDefinition]  # ty: ignore[incompatible-attribute-override]
    """List of definitions of parameters used in the model."""

    @classmethod
    def from_parts(cls, parts: List["RemindMFAPartialDefinition"]) -> "RemindMFADefinition":
        """Combine partial definitions (e.g. a core definition and optional modules) into one
        definition. The parts are only validated together, so a part may use dimensions or
        processes declared in another part."""
        merged = {
            name: [item for part in parts for item in getattr(part, name)]
            for name in cls.model_fields
        }
        return cls(**merged)


class RemindMFAPartialDefinition(RemindMFADefinition):
    """Part of an MFA definition, e.g. an optional model module that is only added to the
    definition if it is active. Missing fields default to empty lists. Not validated on its own,
    only once combined to a full definition by `RemindMFADefinition.from_parts`."""

    @model_validator(mode="before")
    @classmethod
    def default_to_empty(cls, data: dict) -> dict:
        return {name: [] for name in cls.model_fields} | data

    @model_validator(mode="after")
    def check_dimension_letters(self):
        return self


def trade_parameters_read_from_data(
    cfg: CommonCfg, trades: list[TradeDefinition]
) -> list[RemindMFAParameterDefinition]:
    """Definitions of the parameters holding future trade read from data (e.g. ATLAS output).

    Returns one import and one export parameter per trade market, with the dimensions of that market.
    Call with the *future* trade definitions.
    """
    trades_by_name = {trade.name: trade for trade in trades}
    parameters = []
    for market in cfg.trade.markets_from_data(cfg.model):
        if market not in trades_by_name:
            raise ValueError(
                f"Trade market '{market}' configured in trade.data_markets is not defined for "
                f"model '{cfg.model.value}'. Available markets: {list(trades_by_name)}."
            )
        for direction in ("imports", "exports"):
            parameters.append(
                RemindMFAParameterDefinition(
                    name=f"trade_{market}_{direction}",
                    dim_letters=trades_by_name[market].dim_letters,
                    description=f"Future {market} {direction} read from data instead of being "
                    "extrapolated from historical trade",
                )
            )
    return parameters


OPEN_GEM_MARKETS = {
    ModelNames.STEEL: {"manufactured_products": ("t", "r", "u"), "scrap": ("t", "r")},
    # plastics waste trade is not aligned, since it is a scenario parameter (phased out in BASE)
    ModelNames.PLASTICS: {"manufactured_products": ("t", "r", "u")},
}
"""Trade markets of each material aligned to OPEN-GEM, with the dimensions of their trade ratios."""


def open_gem_parameters(cfg: CommonCfg) -> list[RemindMFAParameterDefinition]:
    """Definitions of the OPEN-GEM trade ratio parameters, if the OPEN-GEM alignment is switched on.

    Returns one import and one export ratio parameter per trade market in `OPEN_GEM_MARKETS`.
    """
    if not cfg.transience.open_gem_alignment:
        return []
    parameters = []
    for market, dim_letters in OPEN_GEM_MARKETS[cfg.model].items():
        for direction in ("imports", "exports"):
            parameters.append(
                RemindMFAParameterDefinition(
                    name=f"{direction}_ratio_{market}_OPEN-GEM",
                    dim_letters=dim_letters,
                    description=f"OPEN-GEM ratio of EU {market} {direction} to demand "
                    "(manufactured products) or production (scrap)",
                    scenario_folder="transience",
                )
            )
    return parameters


class PlainDataPointDefinition(RemindMFABaseModel):

    name: str
    """Name of the data point."""
    description: Optional[str] = None
    """Description of the parameter."""


class ExtrapolationDefinition(RemindMFAParameterDefinition):
    """Declares a parameter whose values are extrapolated from historical to full time.

    Scenario CSV rows supply the endpoint in the `value` column, either as a number
    or as the name of a model parameter whose values serve as the endpoint at the
    row's coordinates (blending toward another parameter).
    """

    dim_letters: tuple[str, ...] = ()
    """Dimensions for scenario data. Leave empty to extend an existing parameter without scenario data."""
    create_new: bool = False
    """Whether to create the extrapolated parameter instead of reading it from input data."""
    blending_function: str = "linear"
    """Blending function to use for extrapolation. Must be one of the functions defined in `remind_mfa.common.data_blending.BLEND_TYPES`."""
    split_dimension_letter: Optional[str] = None
    """Only required if extrapolating a split. Ensures that along the given dimension the values sum up to 1."""
    split_balancing_item: Optional[str] = None
    """Item of the split dimension that absorbs or provides the residual share when other items are
    targeted. Requires split_dimension_letter. Without it, unspecified items scale proportionally."""

    @field_validator("blending_function")
    @classmethod
    def validate_blending_function(cls, value):
        if value not in BLEND_TYPES:
            raise ValueError(f"Unknown blending function '{value}'. Must be one of {BLEND_TYPES}")
        return value

    @model_validator(mode="after")
    def validate_split_settings(self):
        if self.split_balancing_item is not None and self.split_dimension_letter is None:
            raise ValueError(
                f"'{self.name}': split_balancing_item requires split_dimension_letter."
            )
        if self.split_dimension_letter is None:
            return self
        if not self.dim_letters:
            raise ValueError(
                f"'{self.name}': split_dimension_letter is set but dim_letters is empty. "
                "Add split dimension to dim_letters."
            )
        if self.split_dimension_letter not in self.dim_letters:
            raise ValueError(
                f"'{self.name}': split_dimension_letter '{self.split_dimension_letter}' "
                f"is not in dim_letters {self.dim_letters}."
            )
        return self


scenario_parameters = [
    PlainDataPointDefinition(
        name="driver_scen",
        description="Name of the (SSP) scenario to use for all driver parameters with an `S` dimension",
    ),
    PlainDataPointDefinition(
        name="saturation_level",
        description="Saturation level of the in-use stock per capita (t/capita)",
    ),
    RemindMFAParameterDefinition(
        name="n_trend_years",
        dim_letters=("r",),
        description=(
            "Number of most recent historical years used to determine the initial slope of the "
            "critically damped blend of in-use stock inflows"
        ),
    ),
    RemindMFAParameterDefinition(
        name="flow_approaching_time",
        dim_letters=("r",),
        description=(
            "Characteristic timescale in years of the critically damped blend of in-use stock "
            "inflows from historical trends to future values"
        ),
    ),
    ExtrapolationDefinition(
        name="stock_factor",
        dim_letters=("r",),
        create_new=True,
        description="Scaling factor on the extrapolated in-use stock per capita.",
    ),
    ExtrapolationDefinition(
        name="trade_factor",
        dim_letters=("r",),
        create_new=True,
        blending_function="poly_mix",
        description=("Scaling factor on future imports and exports."),
    ),
    ExtrapolationDefinition(
        name="lifetime_factor_nature",
        dim_letters=("r", "u"),  # u dimension necessary for cement
        create_new=True,
        blending_function="poly_mix",
        description=("Lifetime extension factor of new age-cohorts (nature)."),
    ),
    ExtrapolationDefinition(
        name="lifetime_factor_nurture",
        dim_letters=("r", "u"),  # u dimension necessary for cement
        create_new=True,
        blending_function="poly_mix",
        description=("Lifetime extension factor of all age-cohorts by year (nurture)."),
    ),
]
