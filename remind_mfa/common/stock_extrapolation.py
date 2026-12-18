import logging
from unittest import case

import flodym as fd
import numpy as np
from remind_mfa.common.data_blending import PDController
from typing import Tuple, Union, Optional
from pydantic import ConfigDict

from remind_mfa.common.data_transformations import broadcast_trailing_dimensions, Bound, BoundList
from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.helpers import RemindMFABaseModel
from remind_mfa.common.common_config import ModelSwitches
from remind_mfa.common.fit_stocks import StockFitter


class StockExtrapolation(RemindMFABaseModel):
    """
    Class for extrapolating stocks based on historical data and GDP per capita.
    """

    model_config = ConfigDict(extra="allow")

    cfg: ModelSwitches
    """Configuration for the model."""
    historical_stocks: fd.FlodymArray
    """Historical stock data, normalized to a target saturation level of 1."""
    dims: fd.DimensionSet
    """Dimension set for the data."""
    parameters: dict[str, fd.Parameter]
    """Parameters for the extrapolation."""
    do_gdppc_accumulation: bool = True
    """do_gdppc_accumulation (bool): Flag to perform GDP per capita accumulation. Defaults to True."""
    transition_smoothing: str = "critically_damped"
    """transition_smoothing (str): Method for blending between historical and future stock. Possible values are "critically_damped", "shift_zeroth_order", "none". Defaults to "critically_damped"."""
    lifetime: Optional[fd.FlodymArray] = None
    """lifetime of the stock, used to determine the number of timesteps that are used for the average slope calculation in the critically damped blend."""

    def extrapolate(self):
        """Preprocessing and extrapolation."""
        self.set_dims()
        self.calc_needed_arrays()
        self.common_regression()
        self.regional_adaptation()
        # apply stock scenario: scale the extrapolated trajectory before smoothing
        self.fitted_regression[...] = self.fitted_regression * self.parameters["stock_factor"]
        self.smooth_transition()
        # transform back to total stocks
        self.stocks[...] = self.stocks_pc * self.pop
        return self

    def set_dims(self):
        self.historical_dim_letters = self.historical_stocks.dims.letters
        target_dim_letters = ("t",) + self.historical_dim_letters[1:]
        self.dims_out = self.dims[target_dim_letters]

    def calc_needed_arrays(self):
        """Calc drivers (GDP and population) and various variations of it"""
        self.historical_pop = fd.Parameter(dims=self.dims[("h", "r")])
        self.historical_stocks_pc = fd.StockArray(dims=self.dims[self.historical_dim_letters])
        self.stocks_pc = fd.StockArray(dims=self.dims_out)
        self.stocks = fd.StockArray(dims=self.dims_out)

        self.pop = self.parameters["population"]
        self.gdppc = self.parameters["gdppc"]
        self.adapt_gdppc()
        self.historical_pop[...] = self.pop[{"t": self.dims["h"]}]
        self.historical_stocks_pc[...] = self.historical_stocks / self.historical_pop

        self.predictor = self.get_predictor(self.gdppc.values)

    def adapt_gdppc(self):
        if self.do_gdppc_accumulation:
            add_assumption_doc(
                type="model assumption",
                name="Running maximum of GDP per capita",
                description=(
                    "The stock extrapolation uses the highest GDP per capita reached so far, so "
                    "that stocks do not shrink in times of decreasing GDP per capita."
                ),
            )
            self.gdppc = self.gdppc.apply(np.maximum.accumulate, kwargs=dict(axis=0))
        self.gdppc = self.gdppc.cast_to(self.dims_out)

    def get_predictor(self, gdppc: np.ndarray) -> np.ndarray:
        """Log GDP per capita is standardized to have a mean of 0 and a range of approximately 1.
        Designed to also be called from outside the class, e.g. for visualization.

        Args:
            gdppc (np.ndarray): GDP per capita values to use; having this as an input allows to use
              different GDP per capita values for visualization of the regression predictor, for example.

        Returns:
            np.ndarray: The predictor values for the regression
        """
        # Standardize GDPpc:
        # The mean is data-driven and therefore dependent on the predictor, but also unit-independent.
        # Nevertheless, this should not have an impact on the regression result, as it only shifts the values.
        # The range is hardcoded in units of years/$, which makes it independent of the predictor data.
        # This is necessary to ensure comparable regression results on different predictor data.
        # If other units are used, the range needs to be adapted accordingly.
        log_gdppc = np.log10(gdppc)
        normalized_gdppc = (log_gdppc - np.mean(log_gdppc)) / (np.log10(1e5) - np.log10(1e3))
        return normalized_gdppc

    def common_regression(self):
        """Regress over the chosen predictor, common for all regions.
        The extrapolation object contains the pure regression result without any correction or
        fitting to the historical stocks.
        """
        all_weights = (self.gdppc * self.pop).get_shares_over(("r",))
        historical_weights = all_weights[{"t": self.dims["h"]}]
        independent_dims = (self.historical_stocks_pc.dims.index("u"),)
        # the stocks are normalized: the target saturation level is 1 across all regions and end uses
        bound_list = BoundList(
            target_dims=self.dims["u",],
            bound_list=[
                Bound.fixed(var_name="saturation_level", value=1),
                Bound(var_name="growth_rate", lower_bound=0, upper_bound=np.inf),
            ],
        )
        add_assumption_doc(
            type="model assumption",
            name="GDP-weighted common stock regression",
            description=(
                "Historical per-capita in-use stocks of all regions are regressed jointly over "
                "log GDP per capita for each end use, each region weighted by its share in global "
                "GDP. The saturation level is set by the scenario parameter saturation_level; the "
                "growth rate is non-negative."
            ),
        )
        self.extrapolation = self.cfg.stock_extrapolation_class(
            data_to_extrapolate=self.historical_stocks_pc.values,
            predictor_values=self.predictor,
            independent_dims=independent_dims,
            bound_list=bound_list,
            weights=historical_weights.values,
        )
        self.extrapolation.regress()

    def regional_adaptation(self):
        """Makes region-specific alterations to the common regression parameters to better fit
        historical stock trends.
        Minimization of a penalty function is used to find a good compromise between fitting the
        historical data and keeping the regression parameters close to the pure regression.
        Details on the penalty function and the optimization can be found in the StockFitter class.
        """
        # The regional fit keeps the non-negative growth rate of the common regression, but not its
        # saturation level, from which it is meant to deviate.
        bound_list = BoundList(
            target_dims=self.dims[self.historical_dim_letters[1:]],
            bound_list=[Bound(var_name="growth_rate", lower_bound=0, upper_bound=np.inf)],
        )
        add_assumption_doc(
            type="model assumption",
            name="Regional adaptation of the stock regression",
            description=(
                "The regression parameters are adapted per region to fit its historical stocks, "
                "with a penalty on deviations from the common regression. The growth rate stays "
                "non-negative, so the regional curves of per-capita stocks do not decrease with "
                "growing GDP per capita. Where matching a historical decline would need a negative "
                "growth rate, the regional curve is flat instead."
            ),
        )

        # Note that the weights do not necessarily reflect the importance of different metrics during the optimization.
        # This is due to the fact that different metrics may operate on different regimes and have different units.
        penalty_weights = {
            "data_0th_order": 0.2,
            "rel_data_0th_order": 0.25,
            "data_1st_order": 0.4,
            "prms": np.array(
                [
                    0.4,  # saturation_level
                    0.30,  # offset
                    0.10,  # growth_rate
                ]
            ),
        }
        # order of magnitude of a realistic, but significant change / discrepancy
        order_of_magnitude = {
            "data_0th_order": 0.1,
            "rel_data_0th_order": 0.5,
            "data_1st_order": 0.01,  # TODO
            "prms": np.array(
                [
                    0.2,  # saturation_level
                    0.2,  # offset
                    2.0,  # growth_rate
                ]
            ),
        }
        penalty_weights = {
            k: penalty_weights[k] / StockFitter.norm(order_of_magnitude[k]) for k in penalty_weights
        }
        stock_fitter = StockFitter(
            historical_stocks_pc=self.historical_stocks_pc,
            extrapolation=self.extrapolation,
            predictor=self.predictor,
            dims_out=self.dims_out,
            penalty_weights=penalty_weights,
            current_population=self.pop[{"t": self.dims["h"].items[-1]}],
            bound_list=bound_list,
        )
        self.fitted_regression = stock_fitter.fit()

    def smooth_transition(self):
        """The fit function returns a regression which only approximately continues historical trends.
        Here we create a smooth transition between the historical stocks and the fitted regression,
        which is then used as the final extrapolation result.
        """
        stocks_pc_out = np.zeros_like(self.stocks_pc.values)

        match self.transition_smoothing:
            case "none":
                stocks_pc_out[...] = self.fitted_regression.values
            case "critically_damped":
                blender = PDController(
                    time=self.dims["t"].items,
                    historical=self.historical_stocks_pc.values,
                    prediction=self.fitted_regression.values,
                    lifetime=self._prepare_lifetime_for_blender(),
                )
                stock_approaching_time = 50
                add_assumption_doc(
                    type="model assumption",
                    name="Critically damped blend of in-use stocks",
                    value=stock_approaching_time,
                    description=(
                        "Per-capita in-use stocks are blended smoothly from the historical trend to "
                        "the regression with a critically damped blend. The historical trend is "
                        "taken over the last 1 to 10 years, fewer for longer lifetimes. The value is the "
                        "approaching time in years."
                    ),
                )
                stocks_pc_out[...] = blender.blend(stock_approaching_time)
            case "shift_zeroth_order":
                # match last point by adding the difference between the last historical point and the
                # corresponding prediction
                stocks_pc_out[...] = self.fitted_regression.values - (
                    self.fitted_regression.values[self.n_historical - 1, :]
                    - self.historical_stocks_pc.values[self.n_historical - 1, :]
                )
                add_assumption_doc(
                    type="model assumption",
                    name="Usage of zeroth order correction",
                    description=(
                        "Zeroth order correction is used to match the last historical point with the "
                        "extrapolated stock."
                    ),
                )
            case _:
                raise ValueError(f"Unknown stock_correction method: {self.smooth_transition}")

        stocks_pc_out[: self.n_historical, ...] = self.historical_stocks_pc.values
        self.stocks_pc.set_values(stocks_pc_out)

    @property
    def n_historical(self):
        return self.dims["h"].len

    def _prepare_lifetime_for_blender(self):
        if self.lifetime is None:
            return None
        lifetime = self.lifetime.cast_to(self.dims_out)[{"t": self.dims["h"].items[-1]}].values
        return lifetime
