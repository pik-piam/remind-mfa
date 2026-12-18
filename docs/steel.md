# Steel MFA

The steel model builds on the common framework described in [Methodology](methodology.md). This page describes its specifics. The overview is adapted from Section 3.2 of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

## Overview

The steel MFA is shown in the flowchart below. Production covers the stages from crude steel production through forming and manufacturing to final goods. Circular flows reflect the widespread recycling of steel scrap, representing scrap generation at three stages along the life cycle: forming, manufacturing, and end-of-life. Recycling reintroduces scrap into production, but the share of scrap in production is limited, while excess scrap accumulates in a separate stock.

![Flowchart of the prospective steel MFA system](img/drawio/steel.drawio){ page="Page-1" }
*Flowchart of the prospective steel MFA system. Dimensions are given in brackets at the flows. Source: Supplementary Information to [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

## Dimensions

The steel MFA differentiates between four end-use sectors: construction, machinery, products, and transport.

{% include-markdown "steel/definitions/dimensions.md" %}

## Production

Historical crude steel production data is taken from the World Steel Association [@worldsteel2023statisticalyearbook]. Crude steel is produced either from ores or from scrap. It passes through forming and manufacturing, where losses occur, before it enters the in-use stock as end-use products. In the future system, steel production is calculated backwards from the in-use stock inflow, using the forming and manufacturing yields and the trade at the steel and manufactured products markets.

## In-use stock

The in-use stock is extrapolated with the common method described in [Stock extrapolation](methodology.md#stock-extrapolation). The saturation level of the total in-use stock is 10 t/cap in the default scenarios. It is split into end-use categories with the end-use split of high-income regions, weighted with the lifetimes.

### End-use split

Region- and time-specific data on the shares of end-use categories in steel consumption is very limited. The in-use stock inflow is therefore allocated across end-use sectors using shares approximated as a function of GDP per capita, which is informed by regional end-use splits from the literature. The function is constructed from three end-use splits, for low, medium, and high GDP per capita (parameters `end_use_split_low_inco`, `end_use_split_medium_inco`, and `end_use_split_high_inco`). The split for medium GDP per capita is an expert guess, which accounts for the higher share of construction at medium GDP per capita. Between these points, the split is interpolated smoothly over the logarithm of GDP per capita, between the GDP per capita values `end_use_split_gdppc_low` and `end_use_split_gdppc_high`, with the medium split at their geometric mean.

### Lifetimes

Lifetimes are given per end-use category and modelled with log-normal distributions. As part of the scrap calibration (see below), all lifetime means and standard deviations are multiplied by a factor that increases linearly from 0.9 in 1970 to 1.1 in 2020. The standard deviations are additionally multiplied by 1.5 to smooth out unrealistic dips in the stock outflow after rapid stock build-up.

## Circular flows

Steel forming and manufacturing losses [@cullen_mapping_2012] determine the generation of home scrap and new scrap, while the outflow of the in-use stock, multiplied with scrap recovery rates, drives the generation of old scrap. The scrap from all three stages is collected in the scrap pool, from which it is used in scrap-based steel production.

### Hibernation and reuse

30 % of the outflow of the construction stock remains in place as hibernating stock, i.e., steel in obsolete structures that is not recovered. Of the remaining outflow, a share is reused (scenario parameter `reuse_share`) and re-enters the in-use stock, which reduces the demand for new products. Of the remaining end-of-life steel, the recovered share becomes old scrap, while the rest accumulates in the end-of-life waste stock.

### Calibration of scrap use

Historical scrap use is taken from literature data [@birWorldSteelRecyclingInFigures], but the model also predicts scrap use, via the outflow of the in-use stock model and the rates for recovery and losses. The literature data is therefore used to calibrate the parameters of the model, such that the model aligns with the dataset in historical years. Since reliable scrap use data is only available for some world regions, the calibration is performed globally, with factors that depend on time or GDP per capita:

- the lifetime factor described above;
- a factor on the forming and manufacturing losses, decreasing linearly from 1.4 in 1970 to 0.8 in 2020;
- a factor on the recovery odds (the ratio of recovered to unrecovered end-of-life steel), increasing from 0.5 at a GDP per capita of 1000 USD to 1 at 60000 USD, to account for lower collection in poorer regions;
- a share of manufacturing scrap that is lost instead of recycled, decreasing from 0.3 at a GDP per capita of 1000 USD to 0.05 at 60000 USD;
- a factor on the forming loss rate, decreasing from 2.5 at a GDP per capita of 1000 USD to 1 at 60000 USD.

### Maximum scrap share

Steel production can only take a limited share of scrap in its metallic input, to reflect material quality limitations. Available scrap beyond it becomes excess scrap.
From the scrap share in production of the last historical year, the maximum scrap share blends linearly to the scenario target (scenario parameter `max_scrap_share`), which it reaches in the target year and keeps afterwards: by default 0.7 in 2050.

## Trade

Trade is represented for crude and semi-finished steel, end-use products, and scrap, using data from the World Steel Association [@worldsteel2023statisticalyearbook] and BACI [@CEPII2010-23]. The trade of steel and end-use products is extrapolated with the common method described in [Trade](methodology.md#trade). Historical net exports of steel and manufactured products are limited to domestic supply.

### Scrap trade

Future scrap trade is extrapolated from historical trade patterns like the other trades, but driven by the domestic scrap supply instead of demand.
Since steel production can only take a limited share of scrap as input, a region's future scrap net imports are capped at the amount of scrap it can still use in addition to its domestic scrap.
Scrap that is not imported due to this cap remains in the exporting regions.
Scrap that a region still cannot use in its steel production is then redistributed by an auxiliary scrap trade, which is added to the extrapolated scrap trade:
it is exported to regions that have not reached their maximum scrap input, in proportion to their remaining capacity.
Excess scrap only remains where the global scrap supply exceeds the global maximum scrap input.

## Definitions

The following tables are generated automatically from the model definition.

### Processes
The following table lists the processes that are modelled in the steel MFA.

{% include-markdown "steel/definitions/processes.md" %}

### Stocks
The following table presents the processes that are modelled as stocks in the steel MFA with their respective dimensions and the lifetime model that is employed.

{% include-markdown "steel/definitions/stocks.md" %}

### Flows
The following table presents all flows in the steel MFA with their respective dimensions and the processes that they connect.

{% include-markdown "steel/definitions/flows.md" %}

### Trades
Flows that enter or leave markets are the exports and imports of the trades listed in the following table.

{% include-markdown "steel/definitions/trades.md" %}

### Parameters
The following table presents all exogenous parameters in the steel MFA with their respective dimensions and the sources of the respective input data. If no input data source is specified, the parameter is currently estimated based on expert judgement.

{% include-markdown "steel/definitions/parameters.md" %}

### Assumptions
The following table lists the model assumptions of the steel MFA that are set in the model code.

{% include-markdown "steel/assumptions.md" %}

### Scenario parameters
The following list presents the scenario parameters specific to the steel MFA. The scenario parameters common to all models are listed in [Configuration](config.md#scenario-parameters).

{% include-markdown "steel/scenario_parameters.md" %}
