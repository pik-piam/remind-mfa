# Plastics MFA

The plastics model builds on the common framework described in [Methodology](methodology.md). This page describes its specifics. The overview is adapted from Section 3.1 of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

## Overview

The plastics MFA is shown in the flowchart below. It covers the whole life cycle of plastics, from feedstock supply and polymerization through manufacturing and use to end-of-life. The representation of multiple feedstock sources (fossil, bio-based, recycled, and synthetically produced from direct air capture) enables embedded carbon emission balancing: carbon flows, including atmospheric carbon, are tracked consistently across the system to ensure carbon-cycle balancing. Circular flows include reuse, mechanical and chemical recycling alongside the non-circular end-of-life pathways incineration, landfilling, and mismanagement.

![Flowchart of the prospective plastics MFA system](img/drawio/plastics.drawio){ page="Page-1" }
*Flowchart of the prospective plastics MFA system. Dimensions are given in brackets at the flows. Source: Supplementary Information to [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

## Dimensions

The plastics MFA distinguishes eight end-use sectors and thirteen polymers, capturing the sector's high material heterogeneity. The polymers are grouped into three polymer types (plastics, fibres, and rubbers); the polymer type dimension is only used in the historical system, as each polymer belongs to exactly one polymer type. The element dimension separates carbon from all other elements, to track carbon flows.

{% include-markdown "plastics/definitions/dimensions.md" %}

## Production

Historical production is based on data from Plastics Europe [@plastics_europe_knowledge_2025], supplemented with data from Textile Exchange [@textile_exchange_materials_2026] and Industrievereinigung Chemiefaser e.V. [@industrievereinigung_chemiefaser_ev_ivc_chemiefaserproduktion_2025] for synthetic fibre production, and the International Rubber Study Group [@irsg_international_2026] for synthetic rubber production. In the historical system, production flows via the primary market, manufacturing, and the manufactured products market into the in-use stock.

In the future system, the polymerization demand is calculated backwards from the in-use stock inflow. The polymerization feed consists of high value chemicals (HVC), C4 chemicals, and other reactants. The primary HVC demand, i.e., the HVC demand not covered by chemically recycled feedstock, is supplied by fossil, bio-based (scenario parameter `bio_production_rate`), direct air capture (`daccu_production_rate`), and carbon capture and use (CCU) feedstock. The CCU feedstock equals the captured carbon emissions from incineration and chemical recycling (`emission_capture_rate`); the remainder is supplied from fossil feedstock. These rates are zero historically, and their future values are set in the scenario definition.

## In-use stock

The in-use stock is extrapolated with the common method described in [Stock extrapolation](methodology.md#stock-extrapolation). The saturation level of the total in-use stock is 2 t/cap in the default scenarios. It is split into end-use categories with the global end-use shares of the stock inflow in the last historical year, weighted with the lifetimes.

Plastics are a rather recent material with still expanding use, so historical per-capita in-use stocks show no clear signs of saturation even in developed economies. Regions with lower GDP per capita currently have higher stocks per capita than developed regions had at the same GDP per capita in the past. The stock extrapolation is therefore augmented with a time-dependent growth term, which reflects an ongoing expanding market penetration that is independent of GDP growth: the saturation level of each region and end-use category is multiplied by a logistic function over time,

$$
\frac{1}{1 + \exp\left(-4 \cdot 0.02 \, \mathrm{yr}^{-1} \left(t - (1970\,\mathrm{yr} + \bar{\tau}_{r,u})\right)\right)},
$$

where \(\bar{\tau}_{r,u}\) is the mean lifetime of the end-use category. The penetration thus reaches 50 % in 1970 plus the mean lifetime, and 95 % about 37 years later, so that end-use categories with longer lifetimes reach saturation later.

Plastics MFAs often use an inflow-driven dynamic stock model due to mostly short end-use product lifetimes. REMIND-MFA uses a stock-driven model instead, which uses a sub-timestep quadrature of the lifetime function (10 quadrature points per year) similar to the approach proposed by Cencic and Frühwirth ([2025](https://doi.org/10.1111/jiec.70102)). This method ensures consistent flow-to-stock ratios even for short-lived applications such as packaging, while the stock-based approach enables the assessment of circularity interventions based on lifetime extension, as well as temporary demand surges driven by the build-up of long-lived end-use stocks.

To save dimensions and computation time, the stock extrapolation and the dynamic stock model are computed for an auxiliary stock (`use_dsm`) with the dimensions time, region, and end use only. The results are then transferred to the in-use stock of the MFA system, which additionally has the polymer and element dimensions, by multiplying stock, inflow, and outflow with the polymer shares of the stock inflow (`polymer_shares_use_inflow`, held at their last historical value) and the carbon content of the polymers (`carbon_content_polymers`). In the historical system, the inflow into the in-use stock is split into end uses and polymers with exogenous shares, adjusted for trade (see [Trade adjustments](methodology.md#trade-adjustments)).

## Circular flows

The outflow of the in-use stock is first reduced by reuse (scenario parameter `reuse_share`), which re-enters the in-use stock. Of the remaining end-of-life plastics, a share is collected for sorting (`collection_rate`); the uncollected rest is mismanaged and ends up in the uncontrolled stock. The collected waste, corrected for waste trade, is split into the following pathways:

- **Mechanical recycling** (`mechanical_recycling_rate`): the recycled polymers re-enter the primary market. The losses of mechanical recycling are partly uncontrolled and partly incinerated.
- **Chemical recycling** (`chemical_recycling_rate`): the recycled feedstock re-enters HVC production; the remainder is emitted.
- **Landfilling** (`landfill_rate`): historically, the landfill rate is calculated as the remainder of the other end-of-life rates.
- **Incineration**: in the future, incineration receives the remainder of the collected waste.

The shares of these pathways are time-dependent and defined per scenario: from the last historical year, they are extrapolated towards region-specific scenario targets. The carbon emissions from incineration and chemical recycling are partly captured (`emission_capture_rate`) and used as CCU feedstock; the remainder enters the atmosphere.

## Trade

Trade is implemented for primary polymers, end-use products, and waste, with data from BACI [@CEPII2010-23] and UNEP [@UNEP]. Primary and end-use product trade are extrapolated with the common method described in [Trade](methodology.md#trade). Historical net imports of primary polymers are limited to domestic demand; excess net imports of a polymer are first reassigned to other polymers of the same polymer type. Plastic waste trade is not extrapolated, but set exogenously in the scenario definition (scenario parameters `waste_imports` and `waste_exports`); waste exports are limited to the collected waste. Surpluses of mechanically recycled polymers and chemically recycled feedstock, which exceed the domestic demand of a region, are redistributed between regions with auxiliary trade markets (see [Trade adjustments](methodology.md#trade-adjustments)).

## Definitions

The following tables are generated automatically from the model definition.

### Processes
The following table lists the processes that are modelled in the plastics MFA.

{% include-markdown "plastics/definitions/processes.md" %}

### Stocks
The following table presents the processes that are modelled as stocks in the plastics MFA with their respective dimensions and the lifetime model that is employed.

{% include-markdown "plastics/definitions/stocks.md" %}

### Flows
The following table presents all flows in the plastics MFA with their respective dimensions and the processes that they connect.

{% include-markdown "plastics/definitions/flows.md" %}

### Trades
Flows that enter or leave markets are the exports and imports of the trades listed in the following table.

{% include-markdown "plastics/definitions/trades.md" %}

### Parameters
The following table presents all exogenous parameters in the plastics MFA with their respective dimensions and the sources of the respective input data. If no input data source is specified, the parameter is currently estimated based on expert judgement.

{% include-markdown "plastics/definitions/parameters.md" %}

### Assumptions
The following table lists the model assumptions of the plastics MFA that are set in the model code.

{% include-markdown "plastics/assumptions.md" %}

### Scenario parameters
The following list presents the scenario parameters specific to the plastics MFA. The scenario parameters common to all models are listed in [Configuration](config.md#scenario-parameters).

{% include-markdown "plastics/scenario_parameters.md" %}
