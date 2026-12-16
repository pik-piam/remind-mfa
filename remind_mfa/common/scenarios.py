import os
import ast
import csv
import itertools
import logging
import numpy as np
import yaml
import flodym as fd
from pydantic import Field, field_validator, model_validator
from functools import cached_property
from typing import Any, Dict, List, Optional

from remind_mfa.common.common_definition import (
    ExtrapolationDefinition,
    PlainDataPointDefinition,
    RemindMFAParameterDefinition,
)
from remind_mfa.common.helpers import ModelNames, RemindMFABaseModel
from remind_mfa.common.region_aggregation import RegionAggregations

# Declares the numpy dtype of each key of the `extra` column on an extrapolation parameter.
# Strings need a fixed-width dtype: plain `str` would allocate single characters only.
EXTRA_DTYPES = {"year": float, "type": "<U32"}

VALID_TYPES = ("factor", "target")


class ExtrapolationLayer(RemindMFABaseModel):
    """Scenario values of one extrapolation type ('target' or 'factor') of a parameter.

    The value array has dtype object: entries are either numbers or strings naming a
    model parameter that supplies the endpoint at the entry's coordinates. No
    arithmetic may operate on it; the extrapolator resolves it to floats first.
    """

    value: fd.Parameter
    is_set: fd.Parameter | None = None
    """0/1 mask marking coordinates where a scenario row has set a value; distinguishes
    an explicit 0 from an untouched entry."""
    extras: dict[str, fd.Parameter] = Field(default_factory=dict)

    @model_validator(mode="after")
    def init_is_set(self):
        if self.is_set is None:
            self.is_set = fd.Parameter(name=f"{self.value.name}_is_set", dims=self.value.dims)
        return self

    @classmethod
    def empty(cls, name: str, dims: fd.DimensionSet) -> "ExtrapolationLayer":
        """Create a layer without any values set."""
        values = np.zeros(dims.shape, dtype=object)
        return cls(value=fd.Parameter(name=name, dims=dims, values=values))

    @property
    def year(self) -> fd.Parameter | None:
        """Endpoint years of the layer; None if no row of the layer sets a 'year'."""
        return self.extras.get("year")

    def set_value(self, value: float | str, index: dict[str, Any]):
        self._set(self.value, value, index)
        self._set(self.is_set, 1.0, index)

    def set_extras(self, extras: dict[str, Any], index: dict[str, Any]):
        for name, value in extras.items():
            if name not in self.extras:
                self.extras[name] = self._new_extra(name)
            self._set(self.extras[name], value, index)

    def _new_extra(self, name: str) -> fd.Parameter:
        """Allocate the array backing an extra, with the dtype declared in EXTRA_DTYPES."""
        dtype = EXTRA_DTYPES.get(name, float)
        values = np.zeros(self.value.dims.shape, dtype=dtype)
        return fd.Parameter(name=f"{self.value.name}_{name}", dims=self.value.dims, values=values)

    @staticmethod
    def _set(parameter: fd.Parameter, value: float | str, index: dict[str, Any]):
        if index:
            parameter[index] = value
        else:
            parameter[...] = value

    def referenced_parameters(self) -> list[str]:
        """Sorted unique names of model parameters referenced as endpoints in the layer values."""
        return sorted({v for v in self.value.values.flat if isinstance(v, str)})


class ExtrapolationScenarioRow(RemindMFABaseModel):
    """One scenario CSV row (expanded to a single index combination) of an extrapolation."""

    value: Any
    index: dict[str, Any] = {}
    extras: dict[str, Any] = {}


class ExtrapolationScenarioParameter(RemindMFABaseModel):
    """Scenario rows and metadata for one parameter extrapolation.

    Rows are recorded in reading order (parent scenarios first) and resolved into one
    `ExtrapolationLayer` per extrapolation type by `resolve_layers`. A parameter can
    carry a 'target' layer, a 'factor' layer, or both.
    """

    definition: ExtrapolationDefinition
    dims: fd.DimensionSet
    rows: list[ExtrapolationScenarioRow] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_split_balancing_item(self):
        if self.definition.split_balancing_item is None:
            return self
        split_dim = self.dims[self.definition.split_dimension_letter]
        if self.definition.split_balancing_item not in split_dim.items:
            raise ValueError(
                f"Unknown split_balancing_item '{self.definition.split_balancing_item}' for "
                f"'{self.definition.name}': not an item of dimension '{split_dim.name}'."
            )
        return self

    def add_row(self, value: float | str, index: dict[str, Any], extras: dict[str, Any]):
        """Record a scenario row; later rows overwrite earlier ones of the same layer."""
        if value is None:
            raise ValueError(f"Scenario row for '{self.definition.name}' has an empty value.")
        self._check_index(index)
        self.rows.append(ExtrapolationScenarioRow(value=value, index=index, extras=extras))

    def _check_index(self, index: dict[str, Any]):
        """Check that index keys are valid dimension names and index values are valid items."""
        valid_names = set(self.dims.names)
        invalid = [name for name in index if name not in valid_names]
        if invalid:
            raise ValueError(
                f"Scenario row for '{self.definition.name}' indexes dimension(s) {invalid}, "
                f"which are not among its scenario dimensions {sorted(valid_names)}."
            )
        for dim_name, item in index.items():
            dim = self.dims[dim_name]
            if item not in dim.items:
                raise ValueError(
                    f"Scenario row for '{self.definition.name}': '{item}' is not a valid "
                    f"item of dimension '{dim_name}'. Valid items: {dim.items}."
                )

    def referenced_parameters(self) -> list[str]:
        """Sorted unique names of model parameters referenced as endpoints in any layer."""
        layers = self.resolve_layers().values()
        return sorted({ref for layer in layers for ref in layer.referenced_parameters()})

    def resolve_layers(self) -> dict[str | None, ExtrapolationLayer]:
        """Resolve the rows into one layer per extrapolation type, declared via 'type' in 'extra'.

        Within a layer, later rows overwrite earlier ones at the same coordinates (value
        and each extra separately). If the parameter declares a single type, rows without
        'type' in 'extra' follow it, so one declaration (e.g. in the base scenario)
        suffices. If it declares both types, every row must declare its type explicitly.
        Rows of a parameter without any declared type form a layer of type None, which
        is only allowed if no row sets a 'year' (the rows then have no effect).

        Returns:
            Layers keyed by their extrapolation type.

        Raises:
            ValueError: If a type is invalid, rows lack a type although both types are
                declared, or a 'year' is set without any declared type.
        """
        name = self.definition.name
        declared = {str(row.extras["type"]) for row in self.rows if row.extras.get("type")}
        invalid = sorted(declared - set(VALID_TYPES))
        if invalid:
            raise ValueError(
                f"'{name}' declares invalid extrapolation type(s) {invalid}. "
                f"Valid types: {VALID_TYPES}."
            )
        untyped_rows = [row for row in self.rows if not row.extras.get("type")]
        if len(declared) > 1 and untyped_rows:
            indices = ", ".join(str(row.index) for row in untyped_rows[:10])
            raise ValueError(
                f"'{name}' declares several extrapolation types {sorted(declared)}, so each "
                f"scenario row must declare its 'type' in 'extra'. {len(untyped_rows)} row(s) "
                f"lack it, at index {indices}."
            )
        default_type = next(iter(declared)) if len(declared) == 1 else None

        layers: dict[str | None, ExtrapolationLayer] = {}
        for row in self.rows:
            row_type = str(row.extras["type"]) if row.extras.get("type") else default_type
            if row_type not in layers:
                layers[row_type] = ExtrapolationLayer.empty(name, self.dims)
            layer = layers[row_type]
            layer.set_value(row.value, row.index)
            extras = {key: extra for key, extra in row.extras.items() if key != "type"}
            layer.set_extras(extras, row.index)

        untyped_layer = layers.get(None)
        if untyped_layer is not None and untyped_layer.year is not None:
            raise ValueError(
                f"'{name}' has no extrapolation type. Declare it with 'type' in the 'extra' "
                f"column in the scenario CSV; valid types: {VALID_TYPES}."
            )
        return layers


class ScenarioReader(RemindMFABaseModel):
    name: str
    base_path: str
    model: ModelNames
    dims: fd.DimensionSet
    parameter_definitions: List[
        ExtrapolationDefinition | RemindMFAParameterDefinition | PlainDataPointDefinition
    ]
    region_mappings_path: Optional[str] = None
    """Directory of the piamMappings region mapping files, used to resolve aggregate regions."""
    inactive_parameters: set[str] = set()
    """Names of scenario parameters of inactive model modules. Scenario rows setting them are
    skipped, while rows setting parameters that are not defined at all still raise an error."""
    _scenarios: List["Scenario"] = []
    _parameters: dict = {}

    def get_parameters(self) -> dict:
        self.read_all()
        self.init_parameters()
        for scenario in self._scenarios:
            scenario.apply(self._parameters)
        return self._parameters

    def init_parameters(self):
        for param_def in self.parameter_definitions:
            name = param_def.name
            if isinstance(param_def, ExtrapolationDefinition):
                self._parameters[name] = ExtrapolationScenarioParameter(
                    definition=param_def, dims=self.dims[param_def.dim_letters]
                )
            elif isinstance(param_def, RemindMFAParameterDefinition):
                dims = self.dims[param_def.dim_letters]
                self._parameters[name] = fd.Parameter(name=name, dims=dims)
            elif isinstance(param_def, PlainDataPointDefinition):
                self._parameters[name] = None

    def read_all(self):
        name = self.name
        while True:
            scenario = self.read_single(name)
            scenario.filter_data_by_model(self.model)
            scenario.drop_parameters(self.inactive_parameters)
            scenario.data = self._resolve_regions(scenario)
            self._scenarios.insert(0, scenario)
            if scenario.parent is None:
                break
            name = scenario.parent

    @cached_property
    def _region_aggregations(self) -> Optional[RegionAggregations]:
        if self.region_mappings_path is None or "Region" not in self.dims.names:
            return None
        return RegionAggregations(self.region_mappings_path, self.dims["Region"].items)

    def _resolve_regions(self, scenario: "Scenario") -> list:
        """Replace regions not in the current region set by the regions they aggregate.

        Data points with a region that is neither in the current set nor in one of its
        aggregations are skipped.
        """
        if "Region" not in self.dims.names:
            return scenario.data
        regions = self.dims["Region"].items
        data_points = []
        for data_point in scenario.data:
            region = data_point.index.get("Region")
            if region is None or region in regions:
                data_points.append(data_point)
                continue
            aggregations = self._region_aggregations
            members = aggregations.members(region) if aggregations is not None else None
            if not members:
                logging.warning(
                    f"Scenario '{scenario.name}': region '{region}' of '{data_point.parameter}' "
                    "is neither in the current region set nor in its aggregations. Skipping it."
                )
                continue
            logging.info(
                f"Scenario '{scenario.name}': applying '{data_point.parameter}' of aggregate "
                f"region '{region}' to {members}."
            )
            data_points.extend(
                data_point.model_copy(update={"index": {**data_point.index, "Region": member}})
                for member in members
            )
        return data_points

    def read_single(self, name: str) -> "Scenario":
        csv_file = os.path.join(self.base_path, f"{name}.csv")
        if os.path.exists(csv_file):
            return self._read_csv(name, csv_file)
        else:
            raise FileNotFoundError(f"No scenario file found for '{name}' (tried .csv)")

    def _read_csv(self, name: str, file_name: str) -> "Scenario":
        parent = self._read_parent_from_inheritance(name)
        with open(file_name, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(self._iter_active_csv_lines(f))
            data_points = []
            for row in reader:
                data_points.extend(self._parse_csv_row(row))
        return Scenario(name=name, parent=parent, data=data_points)

    @staticmethod
    def _iter_active_csv_lines(file_obj):
        for line in file_obj:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            yield line

    @staticmethod
    def _parse_csv_row(row: dict) -> list:
        value = ScenarioReader._parse_csv_value(row.get("value", ""))
        models_raw = (row.get("models") or "").strip()
        models = ScenarioReader._parse_csv_value(models_raw) if models_raw else None

        index_raw = (row.get("index") or "").strip()
        index_dict = ScenarioReader._parse_dict_column(index_raw) if index_raw else {}

        extra_raw = (row.get("extra") or "").strip()
        extra_dict = ScenarioReader._parse_dict_column(extra_raw) if extra_raw else {}

        index_combinations = ScenarioReader._expand_index(index_dict)

        return [
            ScenarioDataPoint(
                parameter=row["parameter"],
                models=models if models is not None else "all",
                value=value,
                index=combo,
                extra=extra_dict,
            )
            for combo in index_combinations
        ]

    @staticmethod
    def _parse_csv_value(val: str):
        val = val.strip() if val else ""
        if val == "":
            return None
        try:
            return ast.literal_eval(val)
        except ValueError, SyntaxError:
            return val

    @staticmethod
    def _parse_dict_column(s: str) -> dict:
        """Parse a dict from an index or extra column using YAML syntax.

        Accepts the scenario column format used in config files, for example
        ``{year: 2030, type: target}`` or
        ``{Region: [IND, LAM], Function: RS}``.
        """
        s = s.strip()
        if not s:
            return {}
        if not (s.startswith("{") and s.endswith("}")):
            raise ValueError(
                f"Expected a dict (starting with '{{' and ending with '}}'), got: {s!r}"
            )
        try:
            parsed = yaml.safe_load(s)
        except yaml.YAMLError as exc:
            raise ValueError(f"Could not parse YAML dict column {s!r}: {exc}") from exc
        if parsed is None:
            return {}
        if not isinstance(parsed, dict):
            raise ValueError(
                f"Expected a YAML mapping in column value, got: {type(parsed).__name__}"
            )
        return parsed

    @staticmethod
    def _expand_index(index: dict) -> list:
        """Expand list values in an index dict into all index combinations.

        ``{Region: [IND, LAM], Function: RS}`` expands to
        ``[{Region: IND, Function: RS}, {Region: LAM, Function: RS}]``.
        """
        if not index:
            return [{}]
        keys = list(index.keys())
        values_lists = [v if isinstance(v, list) else [v] for v in index.values()]
        return [dict(zip(keys, combo)) for combo in itertools.product(*values_lists)]

    def _read_parent_from_inheritance(self, name: str) -> Optional[str]:
        inheritance_file = os.path.join(self.base_path, "inheritance.csv")
        if not os.path.exists(inheritance_file):
            raise FileNotFoundError(f"inheritance.csv not found in {self.base_path}")
        with open(inheritance_file, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(self._iter_active_csv_lines(f))
            for row in reader:
                if row["scenario"] == name:
                    parent = row.get("parent", "").strip()
                    return parent if parent else None
        return None


class Scenario(RemindMFABaseModel):
    name: str
    parent: Optional[str] = None
    data: List["ScenarioDataPoint"] = []

    def filter_data_by_model(self, model_name: ModelNames):
        self.data = [p for p in self.data if model_name in p.models]

    def drop_parameters(self, names: set[str]):
        """Remove the data points setting any of the given parameters."""
        dropped = sorted({p.parameter for p in self.data if p.parameter in names})
        if dropped:
            logging.debug(
                f"Scenario '{self.name}': skipping inactive scenario parameters {dropped}."
            )
        self.data = [p for p in self.data if p.parameter not in names]

    def apply(self, parameters: dict):
        for data_point in self.data:
            data_point.apply(parameters)


class ScenarioDataPoint(RemindMFABaseModel):
    parameter: str
    models: List[ModelNames] | str = "all"
    index: Dict[str, Any] = {}
    value: Any
    extra: Dict[str, Any] = {}

    @field_validator("models", mode="before")
    @classmethod
    def validate_models(cls, value):
        if isinstance(value, str):
            if value == "all":
                return list(ModelNames)
            else:
                return [ModelNames(v.strip()) for v in value.split(",")]
        return value

    def apply(self, parameters: dict):
        parameter = parameters.get(self.parameter)
        if isinstance(parameter, ExtrapolationScenarioParameter):
            parameter.add_row(self.value, self.index, self.extra)
            return

        self.apply_single(parameters, self.parameter, self.value)
        for extra_name, extra_val in self.extra.items():
            self.apply_single(parameters, f"{self.parameter}_{extra_name}", extra_val)

    def apply_single(self, parameters: dict, param_name: str, val: float):
        if param_name not in parameters:
            raise ValueError(
                f"Scenario data point refers to undefined scenario parameter '{param_name}'. "
                "Scenario parameters must be declared in the scenario parameter definitions."
            )
        parameter = parameters[param_name]
        if isinstance(parameter, fd.Parameter):
            if self.index:
                parameter[self.index] = val
            else:
                parameter[...] = val
        else:
            if self.index:
                raise ValueError("Index should be empty for plain parameters.")
            parameters[param_name] = val
