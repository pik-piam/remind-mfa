# TRANSIENCE

REMIND-MFA is applied in the [TRANSIENCE](https://www.transience.eu/) project. Project-specific extensions, such as the coupling with the ATLAS trade model, are developed in the [`transience` branch](https://github.com/pik-piam/remind-mfa/tree/transience).

## Context

The REMIND-MFA represents one module in a larger framework developed within the [TRANSIENCE](https://www.transience.eu/) (TRANSItioning towards an Efficient, carbon-Neutral Circular European industry) project. The integrated modelling framework MIC3 (Model for European Industry Circularity and Climate Change Mitigation) will explore decarbonisation pathways and circular economy strategies for the European industry.
As a global MFA module, the primary purpose of REMIND-MFA is to provide the international context essential for evaluating material production, trade, and demand flows — particularly relevant for materials such as steel and plastics, whose supply chains are heavily globalised and trade-intensive.
Given the highly international nature of the basic material sectors, analysing their transformation cannot be effectively undertaken without a robust global perspective. Within the MIC3 framework, REMIND-MFA addresses this need by delivering a consistent representation of global material trade flows, including those across EU borders. This enables MIC3 to anchor its European scenarios within a broader international system, accounting for interregional dynamics and trade-related impacts on competitiveness, imports, and exports.

## Coupling with the ATLAS trade model

By default, trade is extrapolated from historical trade (`TradeExtrapolator`). Alternatively, it can be calculated by the ATLAS trade model, a price-sensitive Armington trade model that represents bilateral trade flows driven by projected regional demands from REMIND-MFA, preference shares calibrated to historical trade patterns, and supply cost curves for the raw material production.
See the [ATLAS trade model](atlas/trade/index.md) and [ATLAS data pipeline](atlas/pipeline/index.md) documentation for details.

Make sure you have `pixi` installed (e.g., `curl -fsSL https://pixi.sh/install.sh | sh`).

Run the complete workflow with the MFA-ATLAS-MFA coupling:

```bash
uv run atlas.py couple --model steel
```

`couple` runs MFA with `default,atlas_run1`, copies demand to the data pipeline, runs the ATLAS data pipeline, calibration, validation, and the ATLAS future model, transfers the resulting trade, then runs MFA
with `default,atlas_run2`.

The ATLAS data pipeline builds the inputs of steel and plastics together, so it always needs the
current MFA exports of both models. `couple` therefore runs the first MFA stage and copies the
demand for both models, whichever model is coupled.

Each stage can also be retried or run independently:

```bash
# Run the first MFA stage, for both models
uv run atlas.py run-mfa --model steel --stage one
uv run atlas.py run-mfa --model plastics --stage one

# Copy the generated demand trajectories of both models to the ATLAS data pipeline
uv run atlas.py copy-demands --model steel
uv run atlas.py copy-demands --model plastics

# Run the ATLAS data pipeline to generate trade flows
uv run atlas.py preprocess
uv run atlas.py calibrate
uv run atlas.py validate
uv run atlas.py future

# Copy the generated trade flows back to REMIND-MFA
uv run atlas.py copy-trade

# Run the second MFA stage with the new trade flows
uv run atlas.py run-mfa --model steel --stage two
```

Note: `future` and `couple` accept a few options to control the ATLAS variant, CO2 price, and PkBudg scenario. See `atlas.py future --help` for details. If you pass any of these options, you must also pass them to `copy-trade` so that the correct ATLAS cache is read.

A few more details on the coupling:

1. `uv run remind-mfa --config default --config atlas_run1 --model steel` writes the material
   demand of the traded product to `<export.path>/atlas/` (`steel_demand.csv` per region and year,
   `plastics_demand.csv` additionally per polymer). Trade is extrapolated in this run.
2. ATLAS is run on that demand, and its trade output is converted to the input data format of
   REMIND-MFA, i.e. to one `.cs4r` file per market and trade direction in the input data folder:

    | Model    | Market    | Files                                                          |
    |----------|-----------|----------------------------------------------------------------|
    | steel    | `steel`   | `st_trade_steel_imports.cs4r`, `st_trade_steel_exports.cs4r`     |
    | plastics | `primary` | `pl_trade_primary_imports.cs4r`, `pl_trade_primary_exports.cs4r` |

    The files carry the dimensions of the corresponding trade market in their header line, i.e.
    `* note: dimensions: (Time,Region,value)` for steel and
    `* note: dimensions: (Time,Region,Polymer,value)` for plastics.

    ATLAS trades primary plastics as a single good, so it only gives the total imports and exports
    of each region. These are split into polymers with the polymer shares of the region in the
    latest historical year, and then adjusted by a RAS (iterative proportional fitting): the region
    totals of ATLAS are kept, and global imports and exports of each polymer are made equal. The
    notebook `notebooks/plastics_trade_ras.py` shows the trade before and after this adjustment.

3. `uv run remind-mfa --config default --config atlas_run2 --model steel` reads those files
   instead of extrapolating trade (`trade.source = "data"`). Historical years still use the trade of
   the historical MFA, so only future years come from ATLAS. By default, ATLAS projects in 5-year
   steps. Other future years are later interpolated linearly. Global imports and exports of the data are balanced
   (`trade.balance`).

By default, only the primary market of each material is read from data. Other markets (e.g. steel
scrap or indirect trade) can be added with `trade.data_markets`.

## Integration into MIC3

The model interconnections within MIC3 are shown in [](#fig-mic3). These relationships are described in detail in [D7.3 of the project](https://www.transience.eu/publications/deliverables).

Figure: Information flows and interfaces within the MIC3 framework. { #fig-mic3 }

![MIC3](img/MIC3.png)

REMIND-MFA has interfaces with three other MIC3 modules:

- **EU-MFA**: EU-MFA provides the EU material demand and end-of-life (EoL) flows; REMIND-MFA returns the EU trade flows computed from them.
- **OPEN-GEM**: both models represent trade of raw materials, of scrap, and of manufactured products. Each model takes the trade dynamics from the other where it represents them better (see below). Since REMIND-MFA models physical flows and OPEN-GEM monetary flows, the exchange with OPEN-GEM uses shares and growth rates, not absolute values.
- **FORECAST-Sites**: the European production costs shift the supply cost curves of the ATLAS trade model.

### Inputs from other modules

| Parameter                                   | Source   | Description                                                                                                   |
|---------------------------------------------|----------|---------------------------------------------------------------------------------------------------------------|
| Trade flows                                 | OPEN-GEM | For harmonization of EU trade flows of manufactured products and steel scrap, via the relative change of OPEN-GEM trade ratios (see below) |
| EU material demands and EoL flows           | EU-MFA   | For harmonization of flows within the EUR region between EU-MFA and EU region in REMIND-MFA                                         |
| Production costs                            | FORECAST-Sites | For informing supply cost curves in the price-sensitive Armington trade model ATLAS coupled to REMIND-MFA                |

#### Harmonisation of EU flows with EU-MFA

EU-MFA models the EU at higher sectoral detail and is therefore better suited to represent circular economy strategies. REMIND-MFA embeds the EU flows into the global, mass-balanced trade system. REMIND-MFA therefore takes the EU demand and EoL flows from EU-MFA:

| Variable            | IAMC variable (preliminary)                                     | Unit | Description |
|---------------------|-----------------------------------------------------------------|------|-------------|
| Demand              | `Demand|{Material}|{Sector}|{Product/Polymer}`               | kt   | Material demand in manufactured products (apparent consumption), by sector and polymer (plastics) or product (steel) |
| Stock outflow       | `Stock outflow|{Material}|{Sector}|{Product/Polymer}`        | kt   | EoL material leaving the use stock, by sector and polymer (plastics) or product (steel) |
| Collected EoL       | `Collected EoL material|{Material}|{Sector}|{Product/Polymer}` | kt | Collected EoL material, by sector and polymer (plastics) or product (steel) |
| Sorted EoL          | `Sorted EoL material|{Material}|{Sector}|{Waste Category/Polymer}` | kt | Sorted EoL material, by polymer (plastics) or waste category (steel) |
| Recycled EoL        | `Recycled material|{Material}|{Sector}|{Polymer}`            | kt   | Recycled EoL material, by sector and polymer (plastics only) |

`scripts/map_EU-MFA_flows.py` maps each EU-MFA flow to the dimensions of REMIND-MFA with a
correspondence table and writes `.cs4r` files to `data_in/legacy/transience/<transience_scenario>/`:

- Plastics: the EU-MFA polymers are assigned to the REMIND-MFA polymers (e.g. ABS, SAN, PMMA, PA and PC to `Other thermoplastics`; PS-E to `PS`), and the EU-MFA end-use sectors to the REMIND-MFA sectors (e.g. Agriculture to `Others`, household and commercial packaging to `Packaging`).
- Steel: the EU-MFA end-use sectors are aggregated to the REMIND-MFA goods (Automotive and Other Transport to `Transport`; Mechanical Engineering to `Machinery`; Metalware, Domestic appliances and Miscellaneous to `Products`).
- Regions: EU-MFA delivers steel for EU27+1, which equals `EUR`, but plastics for EU27+3. `EUR` is a subset of EU27+3 (without CHE and NOR), so the plastics flows are scaled by a single population-weighted factor per year.

With `transience_run = true` in the `[<model>.transience]` section of the config, REMIND-MFA uses these flows for `EUR`:

- The EU in-use stock is not projected with the GDP-based stock regression of the other regions. Instead, it is a flow-driven stock whose inflow is the EU-MFA demand and whose outflow is the EU-MFA stock outflow.
- The EoL parameters of `EUR` (collection rate, sorting rates, recycling yields) are computed as ratios of the EU-MFA flows, e.g. collection rate = collected EoL / stock outflow. REMIND-MFA so reproduces the EoL behaviour of EU-MFA at its own resolution.

The EU trade flows are then computed endogenously and returned to EU-MFA (see
[Outputs to other modules](#outputs-to-other-modules)).

#### Alignment of EU trade with OPEN-GEM

REMIND-MFA models trade with methods of different detail. Raw material trade of steel and plastics can be computed by ATLAS, a price-sensitive Armington trade model that models bilateral trade flows driven by projected regional demands, preference shares calibrated to historical trade patterns, and supply cost curves for the raw material production. Here, OPEN-GEM takes the dynamics from REMIND-MFA (see [Outputs to other modules](#outputs-to-other-modules)).
Trade of materials in manufactured products and of scrap, however, is extrapolated from historical trade, keeping the trade patterns constant. Here, OPEN-GEM better reflects changes of the trade patterns with the economic development of the end-use sectors, so REMIND-MFA takes the dynamics of these flows from OPEN-GEM, as described in the following.

OPEN-GEM reports sectoral trade in monetary terms (b$ 2017). Since the sectors do not match the REMIND-MFA goods 1:1 and the material intensity of the economic value can change, the monetary flows are not translated into tonnes. Instead, the EU (`EUR`) trade ratios of REMIND-MFA follow the relative change of the OPEN-GEM trade ratios from a base year (`transience.open_gem_base_year`, default 2025) on (`OpenGemTradeAligner`):

| Model    | Market                  | Ratio (MFA)               | Ratio (OPEN-GEM, EU27)                |
|----------|-------------------------|---------------------------|---------------------------------------|
| steel    | `manufactured_products` | imports, exports / demand | `IMPORTS`, `EXPORTS` / `DEMAND`, per end use |
| steel    | `scrap`                 | imports, exports / collected scrap | `IMPORTS`, `EXPORTS` / `PROD` of IND19 |
| plastics | `manufactured_products` | imports, exports / demand | `IMPORTS`, `EXPORTS` / `DEMAND`, per end use |

The trade in the base year comes from the usual trade extrapolation, and the other regions absorb the change of the EU trade, so global trade stays balanced. The OPEN-GEM sectors are assigned to the REMIND-MFA goods by `sector_mapping_OPEN_GEM.xlsx`.

To run with the alignment:

1. Convert the OPEN-GEM report to `.cs4r` files next to the EU-MFA files of each scenario, in `data_in/legacy/transience/<transience_scenario>/`:

    ```bash
    uv run python scripts/map_OPEN-GEM_trade.py
    ```

    `SCENARIOS` in the script assigns each TRANSIENCE scenario its OPEN-GEM scenario, i.e. the sheet
    `SECTOR_<OPEN-GEM scenario>` of the report. Add new scenarios there. A different report file
    can be passed with `--report`.

2. Set `open_gem_alignment = true` in the `[<model>.transience]` section of the config. The run folder name gets the suffix `_OPEN-GEM`.

#### Steel supply cost curves from FORECAST-Sites

ATLAS describes the steel supply of each region by supply cost curves, which are fitted to the
plant-level costs of [Steel-IQ](atlas/pipeline/workflow.md#stage-a_11-steel-iq-supply-curves). For the European steel supply, these curves can be shifted by the
production costs of the FORECAST-Sites industry model. So far, this is only implemented for steel,
but will be extended to plastics soon.

FORECAST-Sites reports, per European country and scenario (`1` = baseline, `2` = policy):

- the production cost (EUR/t) of `Raw steel` (BF-BOF, DRI-NG-EAF and their CCS variants) and of
  `Secondary steel` (scrap-based EAF),
- the production (Mt/year) per route.

The ATLAS data pipeline reads both from
`ATLAS_Trade_data_pipeline/data/raw_data/MIC3/<input_set>/` (`steel_production_cost.xlsx`,
`steel_production.xlsx`) and processes them in two steps:

1. `A_12a` sums the route volumes into the two product groups and computes the
   production-weighted cost of each group and of the total, per country and for the REMIND region
   `EUR`:

    ```
    cost_total = sum_g(cost_g * production_g) / sum_g(production_g)
    ```

    The FORECAST-Sites costs are partial (e.g. the cost of scrap is not included), so their
    absolute level is not comparable with the full costs of Steel-IQ. Only their change over time
    is used. With the anchor year `a` = 2025 (matched to the Steel-IQ base curve of 2026), the
    additive shift of a scenario track in year `t` is `cost_scen(t) - cost_baseline(a)`

2. `A_11d` adds `delta(t)` to the cost of every Steel-IQ plant in the shifted regions (`EUR`; in
   the ATLAS region set this includes the GBR plants in `NEU`). The shift is parallel: all plants
   get the same shift, so their order on the curve does not change. The shifted curve is refitted
   with the functional form of the unshifted curve of the same region and year
   (`keep_base_fit_model`), so the tracks differ only by the shift. The cost of each Steel-IQ route
   group is shifted by one FORECAST-Sites cost:

    | Steel-IQ route group | FORECAST-Sites cost |
    |----------------------|---------------------|
    | `combined`           | total               |
    | `fossil_unabated`    | raw steel           |
    | `scrap_eaf`          | secondary steel     |

    The CO2 intensities of the plants are not changed.

Each track becomes a supply curve scenario of ATLAS, named `steel_iq-<track>`. Available from the
MIC3 demonstration run are currently:

| Track                 | FORECAST-Sites scenario | Meaning                                      |
|-----------------------|-------------------------| ----------------------------------------------|
| `mic3_baseline`       | baseline                | cost change of the baseline from 2025 on     |
| `mic3_policy`         | policy                  | cost change of the policy scenario from 2025 on |

The FORECAST-Sites costs include its route switches (e.g. to CCS or DRI in the policy scenario),
so they describe the cost change of the European steel supply as a whole. The tracks are therefore
meant for ATLAS runs in which the shifted fossil curve serves all steel demand, i.e. with the
share mode `single-fossil`.

The settings are in the `mic3:` section of `ATLAS_Trade_data_pipeline/config.yaml` (input set,
scenario labels, anchor year, regions, tracks). With `enabled: false`, the pipeline runs without
the FORECAST-Sites files and builds no `mic3_*` tracks.

##### Selecting the FORECAST-Sites scenario in the coupling

The supply curve scenario is set with `--grey-supply-source` of `couple` or `future`:

| Option value             | Supply curves                                    |
|--------------------------|--------------------------------------------------|
| `steel_iq-mic3_baseline` | shifted by the FORECAST-Sites baseline (default) |
| `steel_iq-mic3_policy`   | shifted by the FORECAST-Sites policy scenario    |
| `steel_iq`               | Steel-IQ curves without shift                    |

For example:

```bash
uv run atlas.py couple --model steel --grey-supply-source steel_iq-mic3_policy
```

or, for the ATLAS step only:

```bash
uv run atlas.py future --model steel --share-mode single-fossil --grey-supply-source steel_iq-mic3_policy
uv run atlas.py copy-trade --model steel
```

`couple` uses `--share-mode single-fossil` by default and adds the grey-supply source to the run
folder name of both MFA stages. The track `mic3_policy_notrend` is built by the pipeline but is not
an option of `atlas.py`; it can be selected with `--grey-supply-source steel_iq-mic3_policy_notrend`
of `ATLAS-Trade/run/run_future_scenarios.py`. `copy-trade` reads the latest ATLAS output of the
variant, which does not depend on the grey-supply source, so run `copy-trade` directly after
`future` of the wanted source.

### Outputs to other modules

| Parameter                                   | Sink     | Description                                                                                                   |
|---------------------------------------------|----------|---------------------------------------------------------------------------------------------------------------|
| Trade flows       | EU-MFA   | EU imports and exports of raw materials and of manufactured products, computed from the EU-MFA demand |
| Material flows    | OPEN-GEM | Production, own use, trade and end-use demand for `EUR` and `ROW`, for the alignment of the material input coefficients and trade parameters of OPEN-GEM |
