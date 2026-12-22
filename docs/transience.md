# TRANSIENCE

REMIND-MFA is applied in the [TRANSIENCE](https://www.transience.eu/) project. Project-specific extensions, such as the coupling with the ATLAS trade model, are developed in the [`transience` branch](https://github.com/pik-piam/remind-mfa/tree/transience) and documented in the [TRANSIENCE version of this documentation](https://remind-mfa.readthedocs.io/transience/).

## Context

The REMIND-MFA is planned to be one module in a larger framework developed within the [TRANSIENCE](https://www.transience.eu/) (TRANSItioning towards an Efficient, carbon-Neutral Circular European industry) project. The integrated modelling framework MIC3 (Model for European Industry Circularity and Climate Change Mitigation) will explore decarbonisation pathways and circular economy strategies for the European industry.
As a global MFA module, the primary purpose of REMIND-MFA is to provide the international context essential for evaluating material production, trade, and demand flows — particularly relevant for materials such as steel and plastics, whose supply chains are heavily globalised and trade-intensive.
Given the highly international nature of the basic material sectors, analysing their transformation cannot be effectively undertaken without a robust global perspective. Within the MIC3 framework, REMIND-MFA addresses this need by delivering a consistent representation of global material trade flows, including those across EU borders.

## Integration into MIC3

The model interconnections within MIC3 are shown in [](#fig-mic3). These relationships are described in detail in [D3.3 and D3.4 of the project](https://www.transience.eu/publications/deliverables).
The trade flows of REMIND-MFA are delivered especially to the [EU-MFA](https://transience-eu-mfa.readthedocs.io/) module. REMIND-MFA material flows within Europe are harmonised with those delivered by the EU-MFA module. This enables MIC3 to anchor its European scenarios within a broader international system, accounting for interregional dynamics and trade-related impacts on competitiveness, imports, and exports.

Figure: Planned interfaces in the MIC3 baseline workflow. { #fig-mic3 }

![MIC3](img/MIC3.png)

### Inputs from other modules

| Parameter                                   | Source   | Description                                                                                                   |
|---------------------------------------------|----------|---------------------------------------------------------------------------------------------------------------|
| GDP                                         | OPEN-GEM | As an overarching driver for material demand within the EU region |
| Trade flows                                 | OPEN-GEM | For harmonization of trade flows between OPEN-GEM and REMIND-MFA (requires translation between monetary values and tonnages) |
| EU material demands and other parameters (tbd) | EU-MFA   | For harmonization of flows between EU-MFA and EU region in REMIND-MFA                                         |
| Production costs (shadow prices)            | ITOM     | Eventually for calculating price-sensitive trade (currently planned to use prices from REMIND)                |

### Outputs to other modules

| Parameter                                   | Sink     | Description                                                                                                   |
|---------------------------------------------|----------|---------------------------------------------------------------------------------------------------------------|
| Trade flows                                 | EU-MFA   |   |
| Trade flows                                 | OPEN-GEM | For harmonization of trade flows between OPEN-GEM and REMIND-MFA (requires translation between tonnages and monetary values) |
