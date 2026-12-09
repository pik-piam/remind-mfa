import sys
import numpy as np
import flodym as fd
from pydantic import model_validator, ConfigDict

from remind_mfa.common.data_transformations import broadcast_trailing_dimensions
from remind_mfa.common.trade import Trade
from remind_mfa.common.helpers import RemindMFABaseModel
from remind_mfa.common.data_blending import (
    blend,
    critically_damped_blend,
    DEFAULT_APPROACHING_TIME,
)
from remind_mfa.common.assumptions_doc import add_assumption_doc


class TradeExtrapolator(RemindMFABaseModel):
    """Predict future trade values by extrapolating the trade data using a given scaler."""

    model_config = ConfigDict(extra="allow")

    historical_trade: Trade
    """historical_trade (Trade): Historical trade data."""
    future_trade: Trade
    """future_trade (Trade): Future trade data, which is written to."""
    future_dom_supply: fd.FlodymArray = None
    """future_dom_supply (FlodymArray): The domestic supply values to scale the historical exports by.
    Setting this means calculating trade in forward mode
    """
    future_dom_demand: fd.FlodymArray = None
    """future_dom_demand (FlodymArray): The domestic demand values to scale the historical imports by.
    Setting this means calculating trade in backward mode
    """
    trade_factor: fd.FlodymArray | float = 1.0
    """trade_factor (FlodymArray | float): Scenario factor on the extrapolated trade. Must only
    contain dimensions of the future trade. Defaults to no scaling.
    The factor multiplies both import and export flows (including stopover trade) after they have
    been extrapolated and balanced without it. See :meth:`apply_trade_factor` for how the global
    balance is restored for factors that differ between regions.
    """
    _eps: float = 1e-6
    """Small value to avoid division by zero and to check for near-zero values in the data."""
    _pseudo_activity: float = 1e-2
    """Pseudo-observation of domestic activity, in the unit of the data (t), that trades at the
    global share. It is added to every region's historical driver when its local trade share and
    its relative growth are computed (see :meth:`scaling`). It regularizes regions whose
    historical driver is zero up to round-off (e.g. pure re-exporters, whose net exports were
    capped at their zero domestic supply), where the local share is otherwise undefined. Far
    below the resolution of the trade data, so it does not alter informative local shares.
    """

    @model_validator(mode="after")
    def validate_inputs(self):
        if (self.future_dom_supply is None) == (self.future_dom_demand is None):
            raise ValueError("Exactly one of future_dom_supply or future_dom_demand must be set.")
        if "t" not in (self.future_dom_demand or self.future_dom_supply).dims.letters:
            raise ValueError("Future domestic demand or supply must have a (full) time dimension.")
        if "h" not in self.historical_trade.imports.dims:
            raise ValueError("Historical trade data must have a historical time dimension.")
        if "t" not in self.future_trade.imports.dims:
            raise ValueError("Future trade data must have a time dimension.")
        # all other dims must be the same
        if self.historical_trade.imports.dims.drop("h") != self.future_trade.imports.dims.drop("t"):
            raise ValueError(
                "Apart from time, historical and future trade data must have the same dimensions."
            )
        return self

    def run(self):
        self.set_direction()
        self.extract_attributes()
        self.broadcast_scaler()
        self.get_recent_averages()
        self.calc_trade()

    def set_direction(self):
        """Either future domestic supply or future domestic demand are known.
        The other is calculated together with trade and depends on trade.
        We scale imports with dom. demand and exports with dom. supply, using the same function f:
        imports = f(dom_demand), exports = f(dom_supply)
        The mass balance reads
        total_supply = total demand
        where
        total_supply = dom_supply + imports
        and
        total_demand = dom_demand + exports
        so
        dom_supply + imports = dom_demand + exports
        So the algorithm stays the same if we switch dom_supply with dom_demand AND imports with
        exports. We use this symmetry to use the same code for both cases.
        If we know dom_demand, imports are scaled first, then exports & dom_supply are calculated together.
        If we know dom_supply, exports are scaled first, then imports & dom_demand are calculated together.
        """
        if self.future_dom_supply is not None:
            self.scaler_first = self.future_dom_supply
            self.scaled_first = "exports"
            self.scaled_second = "imports"
        else:
            self.scaler_first = self.future_dom_demand
            self.scaled_first = "imports"
            self.scaled_second = "exports"

    def extract_attributes(self):
        """Get flodym arrays for imports and exports depending on the direction set in
        set_direction.
        """
        self.historical_first = getattr(self.historical_trade, self.scaled_first)
        self.historical_second = getattr(self.historical_trade, self.scaled_second)
        self.future_first = getattr(self.future_trade, self.scaled_first)
        self.future_second = getattr(self.future_trade, self.scaled_second)

    def broadcast_scaler(self):
        """Sum over excess dims of scaler, broadcast across missing dims.
        Makes sure scaler has same dims as trade data.
        """
        self.dims_out = self.future_trade.exports.dims
        common_dims = self.scaler_first.dims.intersect_with(self.dims_out)
        self.scaler_first = self.scaler_first.sum_to(common_dims.letters).cast_to(self.dims_out)

        if self.future_first.dims - self.dims_out:
            raise ValueError(
                "All future trade dimensions must be contained either in scaler or in historical trade."
            )

    def get_recent_averages(self):
        """Calculate weighted average across last few historical years for both imports and exports,
        and for the scaler. These are used as starting points/reference for the extrapolation, to
        avoid extrapolating from a single year which might be an outlier.
        """
        averager = RecentHistoricalAverage(dims=self.historical_first.dims)

        self.historical_first_0 = averager.apply(self.historical_first).cast_to(
            self.dims_out
        )  # * (1 - self.eps)
        self.historical_second_0 = averager.apply(self.historical_second).cast_to(
            self.dims_out
        )  # * (1 - self.eps)
        self.scaler_first_0 = averager.apply(self.scaler_first).cast_to(self.dims_out)
        scaler_second_hist = (
            self.scaler_first[{"t": self.historical_first.dims["h"]}]
            - self.historical_first
            + self.historical_second
        )
        self.scaler_second_0 = averager.apply(scaler_second_hist).cast_to(self.dims_out)

    def calc_trade(self):
        """The actual trade calculations"""

        self.id_hist = {"t": self.historical_first.dims["h"]}
        add_assumption_doc(
            type="model assumption",
            name="Extrapolation of trade",
            description=(
                "Future imports scale with domestic demand and exports with domestic supply, at "
                "the regional trade share averaged over the last five historical years (linearly "
                "decreasing weights). With growing demand or supply, the share converges to the "
                "global share, which it reaches at fifty times the historical value. In "
                "demand-driven trade, exports do not fall below their historical average; in "
                "supply-driven trade, imports do not. Re-export trade scales with global demand "
                "or supply. Global "
                "imports and exports are balanced to their harmonic mean."
            ),
        )
        self.remove_stopover()
        self.scale_first()
        stopover_trade = self.add_stopover()
        self.scale_second(stopover_trade)
        self.blend_transition()
        self.future_trade.balance(to="hmean")
        self.apply_trade_factor()
        self.clip_excess_trade()

    def scale_first(self):
        # scale "first" trade flow (imports in demand-driven mode)
        self.future_first[...] = self.scaling(
            trd_0=self.historical_first_0,
            dom_0=self.scaler_first_0,
            dom=self.scaler_first,
        )
        # make sure historical years equal historical data
        self.future_first[self.id_hist] = self.historical_first

    def remove_stopover(self):
        """Split off "stopover" (re-export) trade before scaling.

        Sometimes trade exceeds domestic supply and demand. For example, a country could have
        zero production (i.e. all supply through imports), but still have some exports, because
        we bundle together trade across several stages along the manufacturing process. So it
        imports semi-finished products and exports finished products. In this case, it makes no
        sense to scale that pass-through trade with domestic supply/demand, as it might grow from
        zero to a finite value, which is an infinite relative growth.
        There are two equal ways to calculate this stopover_trade (equal by the mass balance):
        max(0, exports-dom_supply) or max(0, imports-dom_demand).

        The stopover is both imported and directly re-exported again, so it is subtracted from
        **both** the import and export bases here; the separately scaled stopover is added back to
        **both** future flows (see :meth:`add_stopover` and :meth:`scale_second`). Removing it from
        only one side would leave the other flow's local ratio and the global trade share inflated,
        making it over-grow relative to its domestic driver (which drives domestic supply/demand
        negative for heavy importers/re-exporters).
        """
        self.stopover_0 = (self.historical_second_0 - self.scaler_second_0).maximum(0)
        self.historical_first_0[...] -= self.stopover_0
        self.historical_second_0[...] -= self.stopover_0

    def add_stopover(self) -> fd.FlodymArray:
        """Scale the stopover (re-export) trade and add it to the (already scaled) future first
        flow. Returns the scaled stopover so :meth:`scale_second` adds it to the second flow as
        well, keeping the re-export balanced across both flows.

        Stopover is pass-through trade, decoupled from the transit region's own domestic driver,
        so - unlike :meth:`scale_first` - it is scaled by *global* scaler growth (region-
        independent, per end use).
        """
        global_scaler = self.scaler_first.sum_over("r")
        global_scaler_0 = self.scaler_first_0.sum_over("r").maximum(self._eps)
        stopover_trade = self.stopover_0 * (global_scaler / global_scaler_0)
        self.future_first[...] += stopover_trade
        self.future_first[self.id_hist] = self.historical_first
        return stopover_trade

    def scale_second(self, stopover_trade: fd.FlodymArray):
        """Scale "second" trade flow (exports in demand-driven mode)
        Scaled with the other domestic quantity than the first
        (exports with dom_supply, imports with dom_demand).
        But this depends on the second trade itself, via the mass balance, which results in
        a 2x2 equation system. We solve it with a fixed-point iteration starting from
        historical_second_0.
        """
        self.future_second[...] = self.historical_second_0
        self.future_second[self.id_hist] = self.historical_second
        for _ in range(3):
            self.scaler_second = (
                self.scaler_first - self.future_first + self.future_second + stopover_trade
            )
            self.future_second[...] = self.scaling(
                trd_0=self.historical_second_0,
                dom_0=self.scaler_second_0,
                dom=self.scaler_second,
                reduced_linear=False,
            )
            self.future_second[self.id_hist] = self.historical_second

        self.future_second[...] += stopover_trade
        self.future_second[self.id_hist] = self.historical_second

    def blend_transition(self):
        """Smooth the transition of both trade flows from historical to future years with a
        critically damped blend, before balancing. Negative values are set to zero.
        """
        n_historical = self.historical_first.dims["h"].len
        for future_flow in (self.future_first, self.future_second):
            future_flow[...] = critically_damped_blend(
                future_flow,
                n_historical=n_historical,
                approaching_time=DEFAULT_APPROACHING_TIME,
            ).maximum(0)
        add_assumption_doc(
            type="model assumption",
            name="Critically damped blend of extrapolated trade",
            value=DEFAULT_APPROACHING_TIME,
            description=(
                "Extrapolated imports and exports are blended smoothly from historical trends to the "
                "extrapolated values with a critically damped blend, before they are balanced. "
                "The value is the approaching time in years."
            ),
        )

    def apply_trade_factor(self):
        """Multiply the balanced trade flows with the scenario trade factor and restore the global
        balance.

        A factor that is uniform across regions keeps imports and exports balanced, so it acts
        exactly. A factor that differs between regions generally leaves global imports and exports
        unequal. Since trade requires both a buyer and a seller, the global trade is then limited
        to the smaller of both, and all flows of the larger side are scaled down proportionally.
        The factor is thus exact on the smaller side and an upper bound on the larger side.
        """
        for future_flow in (self.future_trade.imports, self.future_trade.exports):
            future_flow[...] = future_flow * self.trade_factor
        self.future_trade.balance(to="minimum")
        add_assumption_doc(
            type="model assumption",
            name="Balancing of scenario trade factor",
            description=(
                "The scenario trade factor multiplies extrapolated and balanced imports and "
                "exports. If it differs between regions, global trade is limited to the smaller "
                "of global imports and exports, and the larger side is scaled down "
                "proportionally across all regions."
            ),
        )

    def clip_excess_trade(self):
        """Balancing might result in a situation where imports exceed total demand or exports
        exceed total supply, which would lead to a negative flow on one side of the trade
        market. The net flow of the first trade flow is therefore capped at its scaler
        (see :meth:`Trade.cap_net`), which keeps the derived domestic quantity non-negative.
        """
        max_value = self.scaler_first.values.max()
        epsilon = np.finfo(self.scaler_first.values.dtype).eps
        tolerance = epsilon * max_value * 10
        self.future_trade.cap_net(
            limit=self.scaler_first, direction=self.scaled_first, tolerance=tolerance
        )

        assert np.allclose(
            self.future_first.sum_over(
                "r",
            ).values,
            self.future_second.sum_over(
                "r",
            ).values,
            rtol=epsilon * 10,
        )

    def scaling(
        self,
        trd_0: fd.FlodymArray,
        dom_0: fd.FlodymArray,
        dom: fd.FlodymArray,
        reduced_linear: bool = True,
    ) -> fd.FlodymArray:
        """Apply scaling depending on relative change of scaler:
        Base method:
        - linear scaling (exports with production, imports with demand), constant local trade shares
        Modifications:
        - for large relative increases of the scaler, global trade shares (e/p and i/d) slowly
          replace local ones, as such large changes diminish the predictive power of local
          historical trade patterns. Phase-in of global shares is governed by the alpha parameter
        - no scaling for decreasing scaler in future_second
          Rationale:
          - if domestic demand decreases, the standing production might export more
          - if domestic supply (e.g. of EOL material) decreases, more might be imported

        The local and global shares are blended geometrically, ``local**(1-alpha) * global**alpha``.
        The local share is estimated with a pseudo-observation of ``_pseudo_activity`` domestic
        activity trading at the global share (additive smoothing), which is also added to the
        historical and future driver in the relative growth. Where the historical driver is zero
        (up to round-off), the local share thus equals the global one and the growth is "infinite",
        so the global share applies, for either sign of the round-off. Without the smoothing, the
        power ``local**(1-alpha)`` is not Lipschitz continuous at zero: for ``alpha`` close to one,
        a local share of zero yields zero trade, while a round-off sized positive share already
        yields almost the full global-share trade.

        All arrays have the dimensions of the future trade (``dims_out``). Negative values, which
        can only be round-off, are clipped to zero.

        Args:
            trd_0: Historical base of the trade flow to scale: the weighted average
                over the most recent historical years, with the stop-over (re-export) trade
                removed. Constant along the time dimension.
            dom_0: Historical domestic driver of that flow, averaged like ``trd_0``:
                domestic demand for imports, domestic supply for exports. The local trade share
                is ``trd_0 / dom_0`` (smoothed as described above).
            dom: Future domestic driver per year. The extrapolated trade is ``dom``
                times the blended share; the relative growth ``dom / dom_0`` sets ``alpha``.
            reduced_linear: If False, the result is floored at ``trd_0``, so the flow does
                not decrease when its driver shrinks (used for the second flow, see the rationale
                above). Defaults to True.

        Returns:
            Extrapolated trade flow for all years.
        """
        assert np.min(dom.values) >= -1e-6 * np.max(np.abs(dom.values))
        assert np.min(dom_0.values) >= -1e-6 * np.max(np.abs(dom_0.values))
        pseudo_activity = self._pseudo_activity
        trd_0 = trd_0.maximum(0)
        dom = dom.maximum(0)
        dom_0 = dom_0.maximum(0)
        trd_share_glob_0 = (
            trd_0.sum_over(("r",)) / dom_0.sum_over(("r",)).maximum(pseudo_activity)
        ).cast_to(self.dims_out)
        trd_share_loc_0 = (trd_0 + pseudo_activity * trd_share_glob_0) / (dom_0 + pseudo_activity)
        dom_ratio = ((dom + pseudo_activity) / (dom_0 + pseudo_activity)).maximum(1).apply(
            np.log
        ) / np.log(50)
        alpha = blend(
            target_dims=self.dims_out,
            y_lower=0,
            y_upper=1,
            x=dom_ratio,
            x_lower=0,
            x_upper=1,
            type="quintic",
        )
        trd = dom * trd_share_loc_0 ** (1 - alpha) * trd_share_glob_0**alpha

        if reduced_linear:
            return trd
        else:
            return trd.maximum(trd_0)


class RecentHistoricalAverage(RemindMFABaseModel):
    """Extrapolates data by taking the average of the most recent historical years."""

    dims: fd.DimensionSet
    """Dimensions of historical data to take the average over"""
    n_years: int = 5
    """Number of most recent historical years to average over."""
    _weights: fd.FlodymArray = None
    """internal array to be filled with weights"""

    @model_validator(mode="after")
    def validate_dims(self):
        if self.dims.letters[0] != "h":
            raise ValueError("First dimension of dims must be historical time 'h'.")
        return self

    @property
    def weights(self) -> fd.FlodymArray:
        """Weights for the average calculation."""
        if self._weights is None:
            self.init_weights()
        return self._weights

    def init_weights(self):
        n_hist_points = self.dims.shape[0]
        weights_1d = np.maximum(0.0, np.arange(-n_hist_points, 0) + self.n_years + 1)
        weights_1d = weights_1d / weights_1d.sum()
        values = broadcast_trailing_dimensions(weights_1d, self.dims)
        self._weights = fd.FlodymArray(dims=self.dims, values=values)

    def apply(self, data: fd.FlodymArray) -> fd.FlodymArray:
        """Calculates the weighted average over the historical dimension.

        Args:
            data (FlodymArray): Data to average over last historical years. First dimension can be t or h. Must have same shape as self.dims otherwise.

        Returns:
            FlodymArray: Averaged data.
        """
        if "t" in data.dims:
            data = data[{"t": self.dims["h"]}]
        if data.shape != self.dims.shape:
            raise ValueError("Data shape must match the dimensions shape.")
        average = (data * self.weights).sum_over(("h",))
        if np.min(average.values) < -1e-6 * np.max(np.abs(average.values)):
            items = average.items_where(lambda x: x < -1e-6 * np.max(np.abs(x)))
            raise ValueError(f"Negative value in average: {items}")
        else:
            return average
