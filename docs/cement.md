# Cement MFA

The cement model builds on the common framework described in [Methodology](methodology.md). This page describes its specifics. The overview is adapted from Section 3.3 of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

## Overview

The cement MFA is shown in the flowchart below. Production covers not only cement, but also explicitly represents clinker and end-use products. As clinker is the most carbon-intensive material in the value chain, material transformation coefficients such as the clinker-to-cement ratio represent key levers of circular economy interventions. Circular flow modelling reflects the limited recyclability of cement: reuse of concrete elements is represented, while down- and recycling into aggregates and fines is out of scope and, in the latter case, implicitly assumed to play a role in reducing the clinker ratio.

![Flowchart of the prospective cement MFA system](img/cement_layout.png)
*Flowchart of the prospective cement MFA system, without the optional modules described [below](#optional-modules-under-development). Dimensions are given in brackets at the flows. Source: Supplementary Information to [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

## Dimensions

Four end-use sectors (residential, commercial, industrial, and civil engineering) and two construction materials (concrete and mortar) are distinguished. In the future system, the in-use stock is further split into its constituents cement and non-cement (aggregates, water, and other materials), so that the cement content of the stock is tracked explicitly.

{% include-markdown "cement/definitions/dimensions.md" %}

## Production

Historical cement production data are taken from Andrew [@Andrew2019Cement]. The region-specific clinker-to-cement ratio is calculated based on clinker and cement production data [@Andrews2019] wherever available, and informed by GCCA [@GCCA24] elsewhere. Clinker production includes losses as cement kiln dust. Application-specific cement intensities and material losses during construction are based on unpublished data from Kaufmann et al. [@Kaufmann2024].

In the future system, cement demand is calculated backwards from the in-use stock inflow. The newly built stock is split into concrete and mortar with the construction material split (parameter `construction_material_split`, a split of cement mass), and into cement and non-cement with the cement ratio (scenario parameter `cement_ratio`, the mass share of cement in newly produced construction materials). The cement demand of construction, including construction losses, determines the cement production after trade, and the clinker ratio (scenario parameter `clinker_ratio`) determines the clinker demand.

## In-use stock

The in-use stock is extrapolated with the common method described in [Stock extrapolation](methodology.md#stock-extrapolation). The stock is measured in the mass of the end-use products, i.e., of concrete and mortar. The saturation level of the total in-use stock is 180 t/cap in the default scenarios, which corresponds to about 24 t cement/cap at historical cement ratios. It is split into end-use categories with the regional end-use split, weighted with the lifetimes.

The in-use stock model is based on regionally differentiated data for both lifetimes and end-use shares [@Kaufmann2024], further resolved by end use. Lifetimes are modelled with log-normal distributions, with a standard deviation proportional to the mean lifetime. The mean lifetime and its standard deviation can be varied in the scenario definition (scenario parameters `lifetime_mean` and `lifetime_std`). If the lifetimes of new age-cohorts are extended in a scenario (scenario parameter `lifetime_factor_nature`), the regional lifetimes converge towards the GDP-weighted mean lifetime of the last historical year: a lifetime equal to this reference lifetime is extended by the given factor, while the gap of other regional lifetimes to the reference shrinks by the factor raised to the power of −3. Lifetimes are never reduced.

## Circular flows

30 % of the outflow of the in-use stock remains in place as hibernating stock, i.e., structures that are not used anymore but are not demolished. Of the demolished construction materials, a share is reused (scenario parameter `reuse_share`, per construction material) and re-enters the in-use stock, which reduces the demand for new construction. Reused material is assigned the cement ratio of new construction in the year of reuse. The remaining demolished material accumulates in the end-of-life waste stock.

## Trade

Trade is explicitly represented for clinker and cement using data from BACI [@CEPII2010-23], while end-use products are treated as non-tradable, reflecting their fixed location. Both trades are extrapolated with the common method described in [Trade](methodology.md#trade). Historical trade is balanced to global imports. Historical net exports of cement are limited to domestic supply, and historical net imports of clinker are limited to domestic demand.

## Optional modules (under development)

Two further modules of the cement model are still under development. They are deactivated by default, are not part of the standard results, and their methods and data may change. The definition tables and scenario parameters below only describe the core model.

### Carbonation

The carbonation module accounts for process CO₂ emissions from the calcination of clinker (including cement kiln dust) and for the CO₂ that is taken up by cement products again through carbonation. Uptake is tracked for construction waste, in-use stocks (including reused products) and end-of-life waste. It adds the atmosphere and the carbonated CO₂ as stocks to the future MFA, and requires additional input parameters (`ce_carbonation_*`, `ce_waste_*`, `ce_*_cao_*` etc.).

Activate it with the model switch, and optionally enable its visualization:

    [cement.model_switches]
    carbonation = true

    [cement.visualization]
    carbonation.do_visualize = true

### Bottom-up module and parameter reconciliation

The bottom-up module estimates the concrete in-use stock of buildings from floorspace, residential type, structure type and material intensity, as an independent check of the top-down stock. With parameter reconciliation, uncertain top-down and bottom-up parameters are adjusted iteratively until both stocks agree in the last historical year. The reconciled parameters are then used in the future projection, which additionally runs at a finer end-use resolution (extended end use, structure). It adds dimensions (`s`, `c`, `b`, `d`, `e`), parameters (e.g. `floorspace`, `structure_split`, `concrete_building_mi`) and scenario parameters (listed under "Cement (bottom-up module)" in `config/scenarios/README.md`). Scenario rows of the bottom-up parameters are ignored with a log message if the module is not active.

Activate it with the model switch:

    [cement.model_switches]
    parameter_reconciliation = true

## Definitions

The following tables are generated automatically from the model definition.

### Processes
The following table lists the processes that are modelled in the cement MFA.

{% include-markdown "cement/definitions/processes.md" %}

### Stocks
The following table presents the processes that are modelled as stocks in the cement MFA with their respective dimensions and the lifetime model that is employed.

{% include-markdown "cement/definitions/stocks.md" %}

### Flows
The following table presents all flows in the cement MFA with their respective dimensions and the processes that they connect.

{% include-markdown "cement/definitions/flows.md" %}

### Trades
Flows that enter or leave markets are the exports and imports of the trades listed in the following table.

{% include-markdown "cement/definitions/trades.md" %}

### Parameters
The following table presents all exogenous parameters in the cement MFA with their respective dimensions and the sources of the respective input data. If no input data source is specified, the parameter is currently estimated based on expert judgement.

{% include-markdown "cement/definitions/parameters.md" %}

### Assumptions
The following table lists the model assumptions of the cement MFA that are set in the model code.

{% include-markdown "cement/assumptions.md" %}

### Scenario parameters
The following list presents the scenario parameters specific to the cement MFA. The scenario parameters common to all models are listed in [Configuration](config.md#scenario-parameters).

{% include-markdown "cement/scenario_parameters.md" end="### Cement (bottom-up module)" %}
