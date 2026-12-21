# Scenarios Framework

A scenario parameter only affects the future. Anything that influences the historical years is a model assumption, set in the model code and documented with `add_assumption_doc`.

The scenario is selected in the TOML config:

    [base.model_switches]
    scenario = "SSP1"

---

## Inheritance

`inheritance.csv` assigns each scenario its parent (empty for a root scenario):

    scenario,parent
    BASE,
    SSP1,BASE
    SSP1_CE,SSP1

The `ScenarioReader` walks up the chain and applies the CSV files from the root to the selected scenario, so `SSP1_CE` applies `BASE.csv`, then `SSP1.csv`, then `SSP1_CE.csv`. A child scenario therefore only contains parameters that differ from its parent. `BASE` holds the model and scenario defaults; it sets no `driver_scen` and is not run directly.

Within each scenario file, lines are read from top to bottom and overwrite each other.
This allows, for example, to first set a parameter for all regions and then overwrite one region
with a different value.

---

## Scenario CSV Files

Each `<scenario>.csv` has one row per data point:

| Column        | Required | Description |
|---------------|----------|-------------|
| `parameter`   | ✅ | Name of a defined scenario parameter (see [Defining Parameters](#defining-parameters)). |
| `value`       | ✅ | Value to assign. Numbers are parsed as `int` or `float`, other strings are kept as-is (e.g. the scenario name of `driver_scen`, or a parameter name as extrapolation endpoint). |
| `models`      | ❌ | `all` (default) or a list of model names, e.g. `steel` or `"steel, plastics"`. Rows for other models are ignored. |
| `index`       | ❌ | Dimension items to set, e.g. `"{Region: EUR, Function: Res}"`. Keys are dimension names, not letters. A value can be a list, `"{Region: [EUR, USA]}"`; several lists are expanded via cross-product. If empty, the whole array is set. Not allowed for scalar parameters. |
| `extra`       | ❌ | Auxiliary values, e.g. `"{uncertainty: 0.05}"`. Each key sets a parameter named `<parameter>_<key>`, which must be defined separately. For extrapolated parameters, the keys `year` and `type` control the extrapolation instead (see [Parameter Extrapolation](#parameter-extrapolation)). |
| `description` | ❌ | Comment, not read by the model. |

Dicts in `index` and `extra` use YAML syntax: keys and string values need no quotes. Since they contain commas, the cell must be wrapped in double quotes. Empty lines and lines starting with `#` are ignored.

**Example:**

    parameter,models,value,extra,index,description
    recycling_rate,steel,0.6,"{uncertainty: 0.1}",
    recycling_rate,steel,0.7,"{Region: [CHA, IND, OAS]}",
    growth_factor,all,1.2,,,

Row 1 sets `recycling_rate` to `0.6` and `recycling_rate_uncertainty` to `0.1` for all regions in the steel model. Row 2 overwrites the values (but not the uncertainty) for three regions, and keeps it to the above values for the rest. Row 3 sets the whole `growth_factor` array to `1.2` for all models.

### Aggregate Regions

Region sets form a hierarchy: `iso249` → `gtap155` → `eu21` → `h12`. A `Region` in `index` that is not in the current region set, but in one of its aggregations, is applied to all regions it consists of (logged as info). E.g. `{Region: EUR}` in an `eu21` run sets `DEU`, `FRA`, `UKI`, etc.; this also works within lists. Regions in neither set are skipped with a warning. The mappings are read from the `data_in/piam_mappings` submodule (`regional/regionmappingH12.csv`, `regional/regionmapping_21_EU11.csv`, `regional/regionmappingGTAP12custom.csv`).

---

## Defining Parameters

Common parameters are defined in the list `scenario_parameters` in `remind_mfa/common/common_definition.py`, model-specific ones in the list `scenario_parameters` in `remind_mfa/<model>/<model>_definition.py`. The latter is assigned to `custom_scn_prm_def` on the model class; both lists are merged and passed to the `ScenarioReader`. Three definition types exist:

    RemindMFAParameterDefinition(name="recycling_rate", dim_letters=("r",))  # array, initialized to zero
    PlainDataPointDefinition(name="carbon_tax")                              # scalar, initialized to None
    ExtrapolationDefinition(name="collection_rate", dim_letters=("r",))      # extrapolated parameter

After reading, `self.scenario_parameters[<name>]` of the model and MFA system holds a `flodym.Parameter` (array) or a plain value (scalar), the use of which can be implemented in the different calculation routines. The `extra` column does not create definitions: `{uncertainty: 0.05}` on `recycling_rate` requires a definition of `recycling_rate_uncertainty`. Each definition should have a `description`; it appears in the [Parameter Overview](#parameter-overview) at the end of this file.

---

## Parameter Extrapolation

After the historical MFA run, each parameter with an `ExtrapolationDefinition` is extended to the full time dimension `t`. The model parameter of the same name (from input data or computed in the model) first gets a baseline: with dimension `h`, the last historical value is continued; with `t`, the existing future values are kept; without a time dimension, the values are held constant. Entries with scenario data then blend from this baseline to a scenario endpoint, all other entries keep the baseline. Historical values are never changed. Afterwards, the result is accessed via `self.parameters[<name>]`.

The definition in the code holds some modelling decisions, like the blending function (such as linear, or several s-shaped variants). The scenario CSV holds the scenario decisions: `value` gives the endpoint, `extra` controls the blend, e.g. `"{year: 2060, type: target}"`:

| Key    | Description |
|--------|-------------|
| `year` | Year by which the endpoint is reached; afterwards the value is held constant. Must lie after the last historical year, else an error is raised. Values without `year` have no effect and trigger a warning. |
| `type` | `target`: blend from the last historical value to `value` (an existing future trajectory is ignored). `factor`: multiply by a factor that blends from 1 to `value`. |

A parameter can have a `target` layer, a `factor` layer, or both. Each layer has its own values and years. The target is applied first, then the result is multiplied by the factor: `value(t) = T(t) · F(t)`. Here `T(t)` is the target blend (the baseline where no target is set) and `F(t)` the factor blend (1 where no factor is set). The factor thus scales the whole value, including the part that has not yet converged to the target. Without a target, the factor scales the baseline.

Rules for the types:

- Within a layer, later rows overwrite earlier ones at the same coordinates, separately for `value` and each `extra` key. Rows of different layers never overwrite each other.
- If a parameter declares a single type, rows without `type` follow it. Declaring it on one row (e.g. in `BASE`) covers all rows, including inherited ones.
- If a parameter declares both types, every row must declare its `type`.
- An invalid `type`, or `year` without any declared type, raises an error.
- A new parameter (`create_new` in its definition) supports only one type: `factor` (baseline 1.0) or `target` (baseline 0.0). Both together raise an error.
- Without any scenario rows, the parameter keeps its baseline, e.g. `polymer_shares_use_inflow`.

Instead of a number, `value` can name another parameter, whose values serve as endpoint at the same coordinates. E.g. a structure split can converge to a world-average split read from mrmfa. The referenced parameter must not have the dimension `h` or dimensions the extrapolated parameter lacks. If it is itself extrapolated, it is extrapolated first; circular references raise an error.

**Example:** the cement ratio converges to a global target, here the (illustrative) parameter `cement_ratio_target`, by 2060. A policy can reduce the cement ratio in two different ways:

*Scaling the parameter.* Use this when a measure acts on the quantity itself, independent of where it converges. Example: material efficiency in construction lowers the cement content of all new concrete and mortar by 5% by 2100, in every region, also in regions without a target. A `factor` row on `cement_ratio` itself multiplies the whole result:

    parameter,models,value,extra,index,description
    cement_ratio,cement,cement_ratio_target,"{year: 2060, type: target}",,
    cement_ratio,cement,0.95,"{year: 2100, type: factor}",,

The cement ratio follows `Target(t) · Factor(t)`. The factor also scales the part of the path that has not yet converged. After 2100 the value is 95% of the target.

*Scaling the target.* Use this when a measure changes the benchmark that regions converge to. Example: best practice improves, so the global reference ratio that high-cement regions adopt by 2060 is 5% lower. Entries that do not converge to the target are not affected. A `factor` row on the referenced parameter changes only the endpoint:

    parameter,models,value,extra,index,description
    cement_ratio,cement,cement_ratio_target,"{year: 2060, type: target}",,
    cement_ratio_target,cement,0.95,"{year: 2060, type: factor}",,

`cement_ratio_target` needs its own `ExtrapolationDefinition` to take scenario rows. It is extrapolated first, and `cement_ratio` then converges to the scaled target by 2060. From 2060 on, the value is 95% of the original target, as in the first case from 2100 on. The transition differs: here the cement ratio blends directly to the scaled target, while in the first case a separate factor blend is applied on top of the target blend.

Both rows of the first case declare their `type`, as required when a parameter has both types. A single row can be overridden for some coordinates, e.g. `cement_ratio,cement,0.15,"{type: target}","{Region: [CHA, IND]}",` replaces only the target value for two regions and keeps their target year and the factor layer. Further, it is possible to set different values to each `year`, as they represent distinct scenario assumptions.

---

## Parameter Overview

The following sections are generated by the docs export from the scenario parameter definitions (see [Defining Parameters](#defining-parameters)) and list all parameters, including those of inactive model modules.

<!-- GENERATED SECTION COMMON. DO NOT EDIT BY HAND: THE DOCS EXPORT OVERWRITES IT. -->

### Common

- **`driver_scen`**\
  *Type: plain*\
  Name of the (SSP) scenario to use for all driver parameters with an `S` dimension
- **`saturation_level`**\
  *Type: plain*\
  Saturation level of the in-use stock per capita (t/capita)
- **`n_trend_years`**\
  *Type: array; Dimensions: r*\
  Number of most recent historical years used to determine the initial slope of the critically damped blend of in-use stock inflows
- **`flow_approaching_time`**\
  *Type: array; Dimensions: r*\
  Characteristic timescale in years of the critically damped blend of in-use stock inflows from historical trends to future values
- **`stock_factor`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Scaling factor on the extrapolated in-use stock per capita.
- **`trade_factor`**\
  *Type: extrapolation (poly_mix); Dimensions: r*\
  Scaling factor on future imports and exports.
- **`lifetime_factor_nature`**\
  *Type: extrapolation (poly_mix); Dimensions: r, u*\
  Lifetime extension factor of new age-cohorts (nature).
- **`lifetime_factor_nurture`**\
  *Type: extrapolation (poly_mix); Dimensions: r, u*\
  Lifetime extension factor of all age-cohorts by year (nurture).

<!-- GENERATED SECTION PLASTICS. DO NOT EDIT BY HAND: THE DOCS EXPORT OVERWRITES IT. -->

### Plastics

- **`waste_imports`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Plastic waste imports.
- **`waste_exports`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Plastic waste exports.
- **`collection_rate`**\
  *Type: extrapolation (converge_quadratic); Dimensions: r*\
  Share of non-reused end-of-life plastics that is collected for sorting.
- **`landfill_rate`**\
  *Type: extrapolation (converge_quadratic); Dimensions: r*\
  Share of collected waste that is landfilled.
- **`mechanical_recycling_rate`**\
  *Type: extrapolation (converge_quadratic); Dimensions: r*\
  Share of collected waste sent for mechanical recycling.
- **`chemical_recycling_rate`**\
  *Type: extrapolation (hermite); Dimensions: r*\
  Share of collected waste sent for chemical recycling.
- **`bio_production_rate`**\
  *Type: extrapolation (hermite); Dimensions: r*\
  Share of primary HVC production from bio-based feedstock.
- **`daccu_production_rate`**\
  *Type: extrapolation (hermite); Dimensions: r*\
  Share of primary HVC production from DACCU feedstock.
- **`emission_capture_rate`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Share of carbon emissions from incineration and chemical recycling that is captured.
- **`polymer_shares_use_inflow`**\
  *Type: extrapolation (linear)*\
  Polymer shares of the in-use stock inflow; held at the last historical value.
- **`reuse_share`**\
  *Type: extrapolation (linear); Dimensions: r, u*\
  Share of end-of-life products that is reused.

<!-- GENERATED SECTION STEEL. DO NOT EDIT BY HAND: THE DOCS EXPORT OVERWRITES IT. -->

### Steel

- **`max_scrap_share`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Maximum share of scrap in the metallic input to steel production.
- **`reuse_share`**\
  *Type: extrapolation (linear); Dimensions: r, u*\
  Share of end-of-life products that is reused.

<!-- GENERATED SECTION CEMENT. DO NOT EDIT BY HAND: THE DOCS EXPORT OVERWRITES IT. -->

### Cement

- **`development_gdppc_low`**\
  *Type: plain*\
  GDP per capita (PPP) below which parameters fully converge to their global means.
- **`development_gdppc_high`**\
  *Type: plain*\
  GDP per capita (PPP) above which regions keep their own parameter values.
- **`clinker_ratio`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Mass share of clinker in newly produced cement.
- **`cement_ratio`**\
  *Type: extrapolation (linear); Dimensions: r, m*\
  Mass share of cement in newly produced construction materials (concrete/mortar).
- **`cement_loss_rate`**\
  *Type: extrapolation (poly_mix); Dimensions: r*\
  Share of cement lost during construction.
- **`construction_material_split`**\
  *Type: extrapolation (poly_mix); Dimensions: r, m*\
  Split of cement use into construction materials (concrete/mortar).
- **`lifetime_mean`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Mean lifetime of cement stocks.
- **`lifetime_std`**\
  *Type: extrapolation (linear); Dimensions: r*\
  Standard deviation of the lifetime of cement stocks.
- **`reuse_share`**\
  *Type: extrapolation (linear); Dimensions: r, m*\
  Share of end-of-life construction materials that is reused.

### Cement (bottom-up module)

- **`floorspace_net_to_gross`**\
  *Type: extrapolation (poly_mix); Dimensions: r, c*\
  Ratio of gross to net floorspace.
- **`unoccupied_floorspace_share`**\
  *Type: extrapolation (poly_mix); Dimensions: r, c*\
  Share of the total floorspace stock that is unoccupied (residential: vacant dwellings and second homes). floorspace_pc covers occupied floorspace only; total stock = occupied / (1 - share).
- **`residential_type_split`**\
  *Type: extrapolation (poly_mix); Dimensions: r, d*\
  Split of residential floor area into single-family and multi-family homes.
- **`structure_split`**\
  *Type: extrapolation (poly_mix); Dimensions: r, b, s*\
  Split of residential and commercial building end uses into structure types.
- **`min_timber_share`**\
  *Type: array; Dimensions: r*\
  Minimum share of timber buildings the structure split converges to.
- **`concrete_building_mi`**\
  *Type: extrapolation (linear); Dimensions: r, b, s*\
  Concrete intensity of floor area (t/m2).
