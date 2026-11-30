### Common

| Parameter | Type | Dimensions | Description |
|---|---|---|---|
| `driver_scen` | plain |  | Name of the (SSP) scenario to use for all driver parameters with an `S` dimension |
| `saturation_level` | plain |  | Saturation level of the in-use stock per capita (t/capita) |
| `n_trend_years` | array | r | Number of most recent historical years used to determine the initial slope of the critically damped blend of in-use stock inflows |
| `flow_approaching_time` | array | r | Characteristic timescale in years of the critically damped blend of in-use stock inflows from historical trends to future values |
| `stock_factor` | extrapolation (linear) | r | Scaling factor on the extrapolated in-use stock per capita, per region. |
| `trade_factor` | extrapolation (poly_mix) | r | Scaling factor on future imports and exports, per region. |
| `lifetime_factor_nature` | extrapolation (poly_mix) | r, u | Lifetime extension factor of new age-cohorts (nature). |
| `lifetime_factor_nurture` | extrapolation (poly_mix) | r, u | Lifetime extension factor of all age-cohorts by year (nurture). |
