### Cement

| Parameter | Type | Dimensions | Description |
|---|---|---|---|
| `development_gdppc_low` | plain |  | GDP per capita (PPP) below which splits fully converge to their global means. |
| `development_gdppc_high` | plain |  | GDP per capita (PPP) above which regions keep their own splits. |
| `clinker_ratio` | extrapolation (linear) | r | Clinker-to-cement mass ratio, per region. |
| `cement_ratio` | extrapolation (linear) | r, m | Mass share of cement in newly produced construction materials, per region and material. |
| `lifetime_mean` | extrapolation (linear) | r | Mean lifetime of cement stocks, per region. |
| `lifetime_std` | extrapolation (linear) | r | Standard deviation of the lifetime of cement stocks, per region. |
| `reuse_share` | extrapolation (linear) | r, m | Share of end-of-life construction materials that is reused, per region and material. |

### Cement (bottom-up module)

| Parameter | Type | Dimensions | Description |
|---|---|---|---|
| `unoccupied_residential_stock_share` | extrapolation (linear) | r | Share of residential stock that is not permanently occupied (vacant dwellings and second homes). |
| `residential_type_split` | extrapolation (poly_mix) | r, d | Split of residential floor area into single-family and multi-family homes. |
| `structure_split` | extrapolation (poly_mix) | r, b, s | Split of building end uses into structure types, per region. |
| `min_timber_share` | array | r | Minimum share of timber buildings the structure split converges to. |
| `concrete_building_mi` | extrapolation (linear) | r, b, s | Material intensity of concrete (t/m2), per region, building end use and structure. |
