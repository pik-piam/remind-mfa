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
