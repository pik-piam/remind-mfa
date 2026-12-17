from typing import List, Optional

from pydantic import field_validator, model_validator
import flodym as fd

from remind_mfa.common.data_blending import BLEND_TYPES
from remind_mfa.common.helpers import (
    RemindMFABaseModel,
)
from remind_mfa.common.common_config import CommonCfg
from remind_mfa.common.trade import TradeDefinition


class RemindMFAParameterDefinition(fd.ParameterDefinition):

    description: Optional[str] = None
    """Description of the parameter."""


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
        name="inflow_factor",
        dim_letters=("r",),
        create_new=True,
        blending_function="converge_quadratic",
        description=(
            "Scaling factor on the future in-use stock inflow (demand for new products), per "
            "region. The in-use stock follows from the scaled inflow."
        ),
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
