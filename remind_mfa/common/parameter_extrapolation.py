import logging
import numpy as np
import flodym as fd
from typing import Dict, Optional
from numbers import Number

from remind_mfa.common.assumptions_doc import add_assumption_doc
from remind_mfa.common.data_blending import blend
from remind_mfa.common.scenarios import ExtrapolationLayer, ExtrapolationScenarioParameter


class ParameterExtrapolation:
    """Extrapolate a parameter into the future, blending to pre-defined scenarios.

    Handles three input cases:

    1. Parameters with 'h' dimension: extended to 't', future filled with the last
       historical value (constant continuation) as baseline
    2. Parameters with 't' dimension: existing future values serve as baseline
    3. Parameters with no time dimension: 't' dimension is added, values constant in time

        On top of the baseline, scenario instructions modify individual
        entries. Its type determines the anchor:

        - **Target** (``{type: target}`` in the ``extra`` column): the entry blends from the
      *last historical value* to the absolute target by the target year. The anchor is
      always the last historical value, independent of the baseline shape — so for a
      't' parameter this ignores any pre-existing future trajectory.
        - **Factor** (``{type: factor}`` in the ``extra`` column): the entry keeps its *baseline*
      and is multiplied by a factor blending from 1 to the given value by the factor year.
      The anchor is the baseline itself — so for a 't' parameter it scales the pre-existing
      future trajectory, and for an 'h'/static one it scales the (constant) last historical value.

    A parameter can carry both a target and a factor layer, each with its own values and
    years. The target blend is applied first, then the result is multiplied by the factor
    blend: ``value(t) = T(t) * F(t)``, where ``T`` is the target blend (baseline where no
    target is set) and ``F`` the factor blend (1 where no factor is set). The factor thus
    scales the whole value, including the part not yet converged to the target.

    Scenario values are either numbers or strings naming another model parameter, in which case
    the values of the referenced parameter at the entry's coordinates serve as the target/factor.

    All other entries keep the baseline. Historical values are always preserved.
    """

    def __init__(
        self,
        scenario_parameter: ExtrapolationScenarioParameter,
        historical_time: fd.Dimension,
        extended_time: fd.Dimension,
        parameters: Optional[Dict[str, fd.Parameter]] = None,
    ):
        self.scenario_parameter = scenario_parameter
        self.definition = scenario_parameter.definition
        self.historical_time = historical_time
        self.extended_time = extended_time
        self.parameters = parameters or {}

    def extrapolate(self, parameter: fd.Parameter, name: str) -> fd.Parameter:
        """Return the extrapolated parameter with full 't' dimension."""
        prepared = self._prepare_parameter(parameter, name)
        last_hist = prepared[{"t": self._last_historical_time}]

        layers = self.scenario_parameter.resolve_layers()
        for layer_type, layer in layers.items():
            label = name if layer_type is None else f"{name} ({layer_type})"
            self._warn_values_without_year(layer, label)
            self._check_years_after_history(layer, label)

        target_layer = layers.get("target")
        is_targeted = self._specified_mask(target_layer, self.scenario_parameter.dims)
        # keep the baseline where no target is specified; targeted entries start at zero
        new_values = prepared * (1 - is_targeted)
        if target_layer is not None and target_layer.year is not None:
            target = self._resolve_endpoint(prepared, target_layer, name)
            new_values = new_values + is_targeted * self._absolute_values(
                last_hist, target, target_layer.year, prepared.dims
            )

        # scale the (target-blended) values by the factor blend where a factor is specified
        factor_layer = layers.get("factor")
        is_factored = self._specified_mask(factor_layer, self.scenario_parameter.dims)
        if factor_layer is not None and factor_layer.year is not None:
            factor = self._resolve_endpoint(prepared, factor_layer, name)
            factor_blend = self._relative_factors(factor, factor_layer.year, prepared.dims)
            new_values = new_values * (1 - is_factored) + is_factored * new_values * factor_blend

        is_specified = is_targeted.maximum(is_factored)
        if self.definition.split_dimension_letter is not None:
            new_values = self._renormalize_split(new_values, prepared, is_specified, name)

        add_assumption_doc(
            type="model switch",
            name=f"Extrapolation of {name}",
            description=self._description(name, is_targeted, is_factored),
        )

        # preserve historical values
        new_param = fd.Parameter(values=new_values.values, dims=prepared.dims, name=name)
        new_param[{"t": self.historical_time}] = prepared[{"t": self.historical_time}]
        return new_param

    def _prepare_parameter(self, parameter: fd.Parameter, name: str) -> fd.Parameter:
        """Return the baseline parameter with 't' dimension.

        - h -> t: historical values kept, future filled with the last historical value
        - static -> t: values constant in time
        - t -> t: returned as-is
        """
        if "t" in parameter.dims.letters:
            # no changes needed
            return parameter

        if "h" in parameter.dims.letters:
            # replace h with t, fill future with last historical value
            new_dims = parameter.dims.replace("h", self.extended_time)
            new_param = fd.Parameter(dims=new_dims, name=name)
            new_param[...] = parameter[{"h": self._last_historical_time}].cast_to(new_dims)
            new_param[{"t": self.historical_time}] = parameter
            return new_param

        # static parameter: add time dimension, but keep values constant in time
        new_dims = parameter.dims.prepend(self.extended_time)
        return parameter.cast_to(new_dims)

    @property
    def _last_historical_time(self) -> Number:
        return self.historical_time.items[-1]

    @staticmethod
    def _specified_mask(
        layer: ExtrapolationLayer | None, dims: fd.DimensionSet
    ) -> fd.FlodymArray:
        """1.0 where the layer sets a target/factor year (> 0), 0.0 elsewhere.

        Without a layer or without years in it, returns zeros on ``dims``.
        """
        if layer is None or layer.year is None:
            return fd.Parameter(dims=dims)
        return layer.year.apply(lambda x: (x > 0).astype(float))

    def _warn_values_without_year(self, layer: ExtrapolationLayer, name: str):
        """Warn about values set at coordinates without a 'year' in 'extra'.

        Such values have no effect: without a year, the entry keeps its baseline.
        """
        is_set = layer.is_set
        no_effect = is_set * (1 - self._specified_mask(layer, is_set.dims))
        slices = no_effect.items_where(lambda x: x > 0.5)
        if slices.size == 0:
            return
        logging.warning(
            f"'{name}' has values set at {len(slices)} coordinate(s) "
            f"without 'year' in 'extra'; they will have no effect: "
            f"{self._format_coordinates(slices)}. Set 'year' in 'extra' or remove the value."
        )

    def _check_years_after_history(self, layer: ExtrapolationLayer, name: str):
        """Raise if a 'year' in 'extra' lies at or before the last historical year.

        The blend anchors at the last historical year; an endpoint year at it would
        divide by zero (yielding NaNs), an earlier one would silently reverse the
        blend so the entry keeps its baseline.
        """
        if layer.year is None:
            return
        invalid = layer.year.items_where(lambda y: (y > 0) & (y <= self._last_historical_time))
        if invalid.size == 0:
            return
        raise ValueError(
            f"'{name}' has 'year' entries in 'extra' at or before the "
            f"last historical year at {len(invalid)} coordinate(s): "
            f"{self._format_coordinates(invalid)}. Endpoint years must lie after the "
            f"historical period, which ends in {self._last_historical_time}."
        )

    @staticmethod
    def _format_coordinates(slices: np.ndarray, max_slices: int = 10) -> str:
        """Render coordinate item tuples (rows of `items_where`) as '(EUR, cement), ...'."""
        coordinates = ", ".join("(" + ", ".join(s) + ")" for s in slices[:max_slices])
        if len(slices) > max_slices:
            coordinates += f" and {len(slices) - max_slices} more"
        return coordinates

    def _resolve_endpoint(
        self,
        prepared: fd.Parameter,
        layer: ExtrapolationLayer,
        name: str,
    ) -> fd.FlodymArray:
        """Resolve the raw layer values (numbers or parameter names) to a float array.

        The raw layer value array has dtype object; string entries name a model
        parameter whose values at the entry's coordinates serve as the endpoint. The
        result spans the prepared dims, so a reference with a 't' dimension yields a
        time-dependent endpoint (trajectory-following).
        """
        values = layer.value.cast_values_to(prepared.dims)
        for ref_name in layer.referenced_parameters():
            reference = self._get_reference(ref_name, prepared, name)
            mask = values == ref_name
            values[mask] = reference.cast_values_to(prepared.dims)[mask]
        return fd.Parameter(
            dims=prepared.dims, values=values.astype(float), name=f"{name}_endpoint"
        )

    def _get_reference(self, ref_name: str, prepared: fd.Parameter, name: str) -> fd.Parameter:
        """Look up and validate a model parameter referenced as an endpoint."""
        if ref_name not in self.parameters:
            raise ValueError(
                f"Parameter '{ref_name}', referenced as endpoint of '{name}', not found "
                "in model parameters. It must be read from input data or computed "
                "before extrapolation."
            )
        reference = self.parameters[ref_name]
        if "h" in reference.dims.letters:
            raise ValueError(
                f"Reference '{ref_name}' for '{name}' has historical time dimension 'h'. "
                "Provide it with a full time dimension or declare it as an extrapolated "
                "scenario parameter (it is then extrapolated first automatically)."
            )
        extra_dims = set(reference.dims.letters) - set(prepared.dims.letters)
        if extra_dims:
            raise ValueError(
                f"Reference '{ref_name}' for '{name}' has dimension(s) {sorted(extra_dims)} "
                f"not present in '{name}' {prepared.dims.letters}."
            )
        return reference

    def _absolute_values(
        self,
        last_hist: fd.FlodymArray,
        target: fd.FlodymArray,
        target_year: fd.FlodymArray,
        target_dims: fd.DimensionSet,
    ) -> fd.FlodymArray:
        """Blend from the last historical value to the absolute target by the target year."""
        return blend(
            target_dims=target_dims,
            y_lower=last_hist,
            y_upper=target,
            x="t",
            x_lower=self._last_historical_time,
            x_upper=target_year,
            type=self.definition.blending_function,
        )

    def _relative_factors(
        self,
        factor: fd.FlodymArray,
        factor_year: fd.FlodymArray,
        target_dims: fd.DimensionSet,
    ) -> fd.FlodymArray:
        """Scaling factors blending from 1 to the scenario factor by the factor year."""
        return blend(
            target_dims=target_dims,
            y_lower=1.0,
            y_upper=factor,
            x="t",
            x_lower=self._last_historical_time,
            x_upper=factor_year,
            type=self.definition.blending_function,
        )

    def _renormalize_split(
        self,
        values: fd.FlodymArray,
        prepared: fd.FlodymArray,
        is_targeted: fd.FlodymArray,
        name: str,
    ) -> fd.FlodymArray:
        """Preserve the sum=1 constraint over the split dimension.

        Targeted entries keep their blended values. The remaining budget is distributed
        in one of two modes, determined per context slice (each combination of non-split,
        non-time index values):

        - **Proportional** (no ``split_balancing_item`` in the definition): unspecified
          entries scale proportionally to their baseline shares so that the sum stays 1.
        - **Receiver** (definition declares ``split_balancing_item``): in slices with a
          targeted entry, unspecified entries keep their baseline; the receiver item
          absorbs whatever share is left so the sum stays 1.

        Either mode raises via the non-negativity assertion if a target is infeasible,
        i.e. it exceeds what the other items hold in the baseline so a share would go
        negative.
        """
        split_letter = self.definition.split_dimension_letter
        is_receiver = self._receiver_mask(prepared, is_targeted, split_letter)
        # 1 where the receiver absorbs in this slice, 0 elsewhere (at most one receiver per slice)
        is_receiver_mode = is_receiver.sum_over(split_letter)

        # Receiver mode: non-targeted entries already hold their baseline in `values`,
        # so the receiver simply absorbs the slice's deviation from 1
        deficit = 1.0 - values.sum_over(split_letter)
        receiver_result = values + deficit * is_receiver

        # Proportional mode: non-targeted entries scale to fill what the targets leave over
        remaining_share = 1.0 - (values * is_targeted).sum_over(split_letter)
        untargeted_baseline_sum = (prepared * (1 - is_targeted)).sum_over(split_letter)
        proportional_result = values * is_targeted + prepared * (1 - is_targeted) * (
            remaining_share / untargeted_baseline_sum.maximum(1e-9)
        )

        new_values = receiver_result * is_receiver_mode + proportional_result * (
            1 - is_receiver_mode
        )

        self._assert_sums_to_one(new_values, prepared, split_letter, name)
        self._assert_non_negative(new_values, name)

        return new_values

    def _receiver_mask(
        self,
        prepared: fd.FlodymArray,
        is_targeted: fd.FlodymArray,
        split_letter: str,
    ) -> fd.FlodymArray:
        """Mark the receiver item where it should absorb the freed share.

        Zero everywhere unless the definition declares a ``split_balancing_item``. Where
        it does, the mask is 1 on that item, but only in slices that (a) have a target
        freeing up share, and (b) do not target the receiver item itself — if the
        receiver is targeted, its target wins and the remaining items scale
        proportionally instead.
        """
        receiver_item = self.definition.split_balancing_item
        if receiver_item is None:
            return fd.Parameter(dims=prepared.dims.drop("t"))

        # mark the item that is meant to receive
        split_dimension = prepared.dims[split_letter]
        is_receiver_item = fd.Parameter(dims=prepared.dims[(split_letter,)])
        is_receiver_item[{split_dimension.name: receiver_item}] = 1.0

        # mark slices that have a targeted entry
        slice_has_target = is_targeted.sum_over(split_letter).apply(lambda x: (x > 0).astype(float))
        # marked receiver x this slice is targeted x the receiver is not targeted
        return is_receiver_item * slice_has_target * (1 - is_targeted)

    def _assert_sums_to_one(
        self,
        values: fd.FlodymArray,
        prepared: fd.FlodymArray,
        split_letter: str,
        name: str,
    ):
        """Check that values sum to 1 over the split dimension wherever the baseline does."""
        sums = values.sum_over(split_letter)
        baseline_sums = prepared.sum_over(split_letter)
        applicable = baseline_sums.apply(lambda x: x > 1e-9)
        deviation = ((sums - 1.0) * applicable).values
        if not np.allclose(deviation, 0.0, atol=1e-6):
            raise ValueError(
                f"'{name}' does not sum to 1 over '{self.definition.split_dimension_letter}' after "
                f"extrapolation. Max deviation on applicable slices: {np.abs(deviation).max():.2e}"
            )

    def _assert_non_negative(self, values: fd.FlodymArray, name: str):
        """Check that no split share is negative after renormalization.

        A negative share arises e.g. when the receiver item must absorb more than the
        targeted entries free up (the baseline of the other items already exceeds the
        remaining share)."""
        min_value = values.values.min()
        if min_value < -1e-6:
            raise ValueError(
                f"'{name}' has negative shares after split renormalization "
                f"(minimum {min_value:.2e}). Check target values, target coordinates, "
                "and the split_balancing_item of the definition."
            )

    def _description(
        self,
        name: str,
        is_targeted: fd.FlodymArray,
        is_factored: fd.FlodymArray,
    ) -> str:
        """Short summary of the applied extrapolation; details are in the scenario config."""
        has_target, has_factor = is_targeted.values.any(), is_factored.values.any()
        if not (has_target or has_factor):
            return (
                f"Parameter '{name}' is extended into the future; "
                "all entries keep their baseline."
            )

        if has_target and has_factor:
            mode = (
                "blending to absolute scenario targets and scaling the result by scenario factors"
            )
        elif has_target:
            mode = "blending to absolute scenario targets"
        else:
            mode = "scaling the baseline by scenario factors"
        sentence = (
            f"Parameter '{name}' is extended into the future, {mode} "
            f"('{self.definition.blending_function}' blend)"
        )
        references = self.scenario_parameter.referenced_parameters()
        if references:
            sentence += ", (partly) converging to " + ", ".join(f"'{r}'" for r in references)
        sentences = [sentence + "."]

        if not is_targeted.maximum(is_factored).values.all():
            sentences.append("Entries without scenario data keep their baseline.")

        if self.definition.split_dimension_letter is not None:
            receiver = self.definition.split_balancing_item
            how = (
                f"'{receiver}' absorbs the freed share"
                if receiver is not None
                else "unspecified entries scale proportionally"
            )
            sentences.append(
                f"The sum=1 constraint over '{self.definition.split_dimension_letter}' "
                f"is preserved ({how})."
            )

        return " ".join(sentences)


class ParameterExtrapolationManager:
    """Applies extrapolation instructions defined by structured scenario parameters."""

    def __init__(
        self,
        historical_time: fd.Dimension,
        extended_time: fd.Dimension,
    ):
        self.historical_time = historical_time
        self.extended_time = extended_time

        if "h" != self.historical_time.letter:
            raise ValueError(f"Historical Time dimension does not have letter 'h'")
        if "t" != self.extended_time.letter:
            raise ValueError(f"New time dimension does not have letter 't'")

    def apply_prm_extrapolation(
        self,
        parameters: Dict[str, fd.Parameter],
        scenario_parameters: Optional[Dict[str, object]] = None,
    ) -> Dict[str, fd.Parameter]:
        """Extrapolate parameters described by structured scenario instructions.

        Only ``ExtrapolationScenarioParameter`` entries are adjusted; all other scenario
        values and model parameters are returned unchanged.

        Extrapolations are processed in dependency order: a parameter referenced as an
        endpoint of another extrapolated parameter is extrapolated first, independent
        of definition order. Ties keep the definition order. Circular references raise.

        A missing parameter with ``create_new`` in its definition is created with baseline
        1.0 if its scenario rows form a factor layer, else 0.0 (target layer). Having both
        a target and a factor layer on a new parameter raises.

        Args:
            parameters: Dictionary of parameters to potentially extrapolate
            scenario_parameters: Scenario values, including structured extrapolation inputs.

        Returns:
            Dictionary of parameters with extrapolations applied where configured
        """
        modified_parameters = parameters.copy()

        extrapolations = {
            name: scenario_parameter
            for name, scenario_parameter in (scenario_parameters or {}).items()
            if isinstance(scenario_parameter, ExtrapolationScenarioParameter)
        }

        for name in self._processing_order(extrapolations):
            scenario_parameter = extrapolations[name]
            param_name = scenario_parameter.definition.name
            if param_name not in modified_parameters:
                if not scenario_parameter.definition.create_new:
                    raise ValueError(
                        f"Parameter '{param_name}' not found in parameters. Use create_new=True to create it."
                    )
                layer_types = set(scenario_parameter.resolve_layers())
                if {"target", "factor"} <= layer_types:
                    raise ValueError(
                        f"New parameter '{param_name}' (create_new) declares both 'target' and "
                        "'factor' rows. A new parameter has no baseline, so it supports only "
                        "one type: 'factor' (baseline 1.0) or 'target' (baseline 0.0)."
                    )
                parameter = fd.Parameter(name=param_name, dims=scenario_parameter.dims)
                parameter[...] = 1.0 if layer_types == {"factor"} else 0.0
            else:
                parameter = modified_parameters[param_name]

            extrapolation = ParameterExtrapolation(
                scenario_parameter=scenario_parameter,
                historical_time=self.historical_time,
                extended_time=self.extended_time,
                parameters=modified_parameters,
            )
            modified_parameters[param_name] = extrapolation.extrapolate(parameter, param_name)

        return modified_parameters

    @staticmethod
    def _processing_order(extrapolations: Dict[str, "ExtrapolationScenarioParameter"]) -> list:
        """Order extrapolations so referenced parameters are processed before referrers.

        Repeatedly picks (in definition order) the parameters whose referenced
        extrapolated parameters are all done. References to plain model parameters
        impose no ordering. Raises if a circular reference prevents progress.
        """
        remaining = dict(extrapolations)
        done = set()
        order = []
        while remaining:
            progress = False
            for name, scenario_parameter in list(remaining.items()):
                open_dependencies = [
                    ref
                    for ref in scenario_parameter.referenced_parameters()
                    if ref in extrapolations and ref not in done
                ]
                if not open_dependencies:
                    order.append(name)
                    done.add(name)
                    del remaining[name]
                    progress = True
            if not progress:
                names = ", ".join(f"'{n}'" for n in remaining)
                raise ValueError(
                    f"Circular reference between extrapolated parameters: {names}. "
                    "Parameters cannot use each other (or themselves) as endpoints."
                )
        return order
