### Plastics

| Parameter | Type | Dimensions | Description |
|---|---|---|---|
| `waste_imports` | extrapolation (linear) | r | Plastic waste imports, per region. |
| `waste_exports` | extrapolation (linear) | r | Plastic waste exports, per region. |
| `collection_rate` | extrapolation (converge_quadratic) | r | Share of non-reused end-of-life plastics that is collected for sorting. |
| `landfill_rate` | extrapolation (converge_quadratic) | r | Share of collected waste that is landfilled. |
| `mechanical_recycling_rate` | extrapolation (converge_quadratic) | r | Share of collected waste that is mechanically recycled. |
| `chemical_recycling_rate` | extrapolation (hermite) | r | Share of collected waste that is chemically recycled. |
| `bio_production_rate` | extrapolation (hermite) | r | Share of primary HVC production from bio-based feedstock. |
| `daccu_production_rate` | extrapolation (hermite) | r | Share of primary HVC production from DACCU feedstock. |
| `emission_capture_rate` | extrapolation (linear) | r | Share of carbon emissions from incineration and chemical recycling that is captured. |
| `polymer_shares_use_inflow` | extrapolation (linear) |  | Polymer shares of the in-use stock inflow; held at the last historical value. |
| `reuse_share` | extrapolation (linear) | r, u | Share of end-of-life products that is reused, per region and end use. |
