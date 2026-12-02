# Methodology

This page describes the methods common to all material models. Large parts of it are adapted from Sections 2.2–2.5 and the Supplementary Information (Section S1) of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The preprint describes model version 1.0.1. Where the current code differs from the preprint, this page describes the current code.

## Concept
Material Flow Analysis (MFA) is a systematic approach to quantifying and analysing the flows and stocks of materials within a defined system, such as a city, region, or entire economy. Central to MFA is the concept of social metabolism, which treats societies as metabolic systems that extract materials from the environment, transform them through economic processes, and eventually release wastes and emissions. In MFA, mass balancing ensures that all material inputs, outputs, and accumulations are accounted for according to the conservation of mass principle. These flows and stocks are represented as multi-dimensional arrays, capturing variations across time, region, material type, element, product, and more [@pauliuk_general_2015].

REMIND-MFA includes MFA models for the basic materials plastics, steel, and cement (see the [scope](scope.md) for further details). It is a global, top-down, economy-wide, stock-driven, prospective MFA model.

## Basic model layout

A simplified common layout illustrating the general structure of the flows, processes, and stocks in the different material MFAs is given in panel a) of Figure 1. The more complex layouts tailored to each material's specifics are given on the pages of the [plastics](plastics.md), [steel](steel.md), and [cement](cement.md) models. The central pillar of the MFA is the in-use stock. The pre-use branch of each MFA includes at least raw material production and the manufacture of end-use products. Both raw materials and end-use products may be traded. After use, materials can move to an obsolete or waste stock, or be recovered for recycling. Scrap material is also traded.

![Common layout and model steps of REMIND-MFA](img/fig1_layout_steps.png)
*Figure 1: a) Simplified common layout of REMIND-MFA. White boxes are processes, red boxes are stocks, arrows are flows. b) Model steps of REMIND-MFA. "Historical" and "Prospective" are two distinct MFA models, where the historical MFA is a reduced production-driven system and the prospective MFA is the full stock-driven MFA. Source: [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

## Material model layouts

The layouts of the three material models are shown in Figure 3. They are more complex than the common layout and tailored to each material's specifics. Dimensions are given in brackets at the flows, and details are described on the pages of the [plastics](plastics.md), [steel](steel.md), and [cement](cement.md) models.

![Layouts and system definition for the three material MFA models](img/fig3_material_layouts.png)
*Figure 3: Layouts and system definition for the three material MFA models. Source: [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

## Model steps

Panel b) of Figure 1 shows the general workflow for each material. The core of the future demand scenarios is a projection of in-use stocks. This is a well-established approach because it is the stock of materials in use, rather than newly produced materials, that delivers services to society [@Haberl17; @Lauinger21; @Pauliuk16]. Each material model in REMIND-MFA therefore consists of two dynamic MFAs, a historical and a prospective one:

1. **Historical data (0).** Since basic material production is quite homogeneous and takes place in a few large-scale plants, historical production data has comparatively broad availability and high reliability.
2. **Forward MFA (1).** The historical MFA system translates production volumes into the flows entering the stock of end-use goods. This includes historical trade flows at different stages of the supply chain, as well as processing and fabrication losses. This flow is split into end-use categories using shares from the literature.
3. **Historical stock (2).** The stock inflow is translated into the build-up of historical stocks over time using an inflow-driven dynamic stock model (DSM) with a lifetime model. This provides historical stock build-up curves over time in every region.
4. **Stock extrapolation (3).** The historical stock build-up is projected into the future, as described in [Stock extrapolation](#stock-extrapolation).
5. **Future stock inflow (4).** The extrapolated stock is used in a stock-driven dynamic stock model to obtain the stock inflow.
6. **Backward MFA (5).** The prospective MFA is calculated backwards from the stock inflow, using the same losses and trade structure as the historical MFA, with trade flows extrapolated into the future as described in [Trade](#trade). This yields future material production trajectories in every region.
7. **End-of-life and circular flows (6).** These flows are only calculated in the prospective system.

## Dynamic stock modelling: top-down approach
Dynamic stock modelling is an essential extension of MFA, providing a way to track how materials accumulate in long-lived goods like buildings, infrastructure, and vehicles [@Deng23]. Lifetime models further enrich this picture by quantifying how long materials remain in use before leaving the in-use stock again. They do this using the lifetime distribution (or its probability density function), from which the share of goods from a given production year that leave the stock by a certain time is derived. By default, REMIND-MFA uses log-normal lifetime distributions (configuration key `model_switches.lifetime_model_name`).

There are two approaches to derive in-use stocks in material flow analyses: bottom-up and top-down. In the bottom-up approach, in-use stocks are quantified for specific products or end-use sectors in which the material of interest is used, and the material in-use stock is calculated as the sum of their respective material contents. While this approach has a high granularity and allows modelling product- or end-use-sector-specific circular economy (CE) measures in great detail, typically not all end-use sectors can be covered, and hence, not the total material demand is modelled.
In REMIND-MFA, we therefore employ a top-down approach, where in-use stocks are derived from statistical data on total material production and end-use splits, i.e., statistics on the share of material that is used in the different end-use sectors.

Scenarios with CE interventions can be derived from a baseline scenario by adjusting the parameters of the stock extrapolation (such as the saturation level or a scaling factor of the extrapolated stock) or other input parameters (such as lifetimes or recycling rates). These are set with the scenario parameters (see [Configuration](config.md#scenario-configuration)).

## Stock extrapolation

A regionally differentiated stock projection algorithm is essential for demand projections. It should continue region-specific historical trends, but also incorporate information from other regions, especially on the relationship between economic growth and material stock growth, where data from developed economies can inform the trajectories of developing economies.
Moreover, to be used flexibly in different coupled modelling frameworks, REMIND-MFA can run with arbitrary regional aggregations and automatically adapts to new socioeconomic background scenarios. To avoid excessive manual parameter adaptation, the stock extrapolation therefore works without region-specific ad-hoc parameter guesses (like saturation levels or growth rates).

To meet these two requirements, a three-step stock extrapolation algorithm is used, consisting of (1) common regression, (2) regional adaptation, and (3) transition smoothing. The steps are illustrated in Figure 2 and described below.

![Steps of the stock extrapolation](img/fig2_stock_extrapolation.png)
*Figure 2: The three steps of the stock extrapolation algorithm, illustrated for steel in Japan as an example. Panel a) is over GDP per capita (log scale), panel b) is over time. Source: [Dürrwächter et al. (2026)](https://doi.org/10.21203/rs.3.rs-11566180/v1), CC BY 4.0.*

### Regression function and normalization

In-use stock per capita for every end-use category is regressed on the logarithm of GDP per capita using a logistic function. Future GDP and population trajectories are taken from the SSPs [@dellink_long-term_2017], which ensures consistency of material demand trajectories with scenario variations there. Since material consumption shows signs of saturation, at least for steel and cement, the s-shaped logistic function is chosen to model in-use material stock developments. It is a common choice in the literature [@Deng23]. The asymptotic total in-use material per capita is prescribed from expert judgement ("saturation level", i.e. the upper asymptote). For the default scenarios, the prescribed values are 2 t/cap for plastics, 10 t/cap for steel, and 180 t concrete/cap for cement, which corresponds to about 24 t cement/cap at historical cement ratios. These are the only required material-specific scenario assumptions (one scalar value per material).

#### Equations

In-use stock per capita for each region and end-use category is regressed on the logarithm of GDP per capita using a logistic function.

To fix conventions, let \(L(p, x)\) be the logistic curve over \(x\) parametrized by \(p = (\alpha, \beta, \gamma)\), that is

$$
L(p, x) = \frac{\alpha}{1 + \exp\left(-4 \gamma (x - \beta)\right)},
$$

where \(\alpha\) is the saturation level, \(\beta\) is the horizontal offset, and \(\gamma\) is the growth rate. We define the normalized logistic function \(\tilde{L}(\varphi, x) = L(p, x) / \alpha\):

$$
\tilde{L}(\varphi, x) = \frac{1}{1 + \exp\left(-4 \gamma (x - \beta)\right)},
$$

with reduced parameters \(\varphi = (\beta, \gamma)\).

The logistic function is the default regression function. Alternatives can be selected with the configuration key `model_switches.stock_extrapolation_class_name` (see `remind_mfa/common/data_extrapolations.py`).

In the following, \(t\) denotes the time variable (year), \(r\) indexes the region, and \(u\) indexes the end-use category.

The saturation level \(\alpha_{\mathrm{tot}}\) of the total in-use stock per capita is prescribed for each material with the scenario parameter `saturation_level`. We multiply \(\alpha_{\mathrm{tot}}\) with lifetime-weighted prescribed limit end-use inflow shares \(\sigma_u\) to obtain the saturation level \(\alpha_u\) for each end-use category \(u\), i.e.,

$$
\alpha_u = \alpha_{\mathrm{tot}} \, \sigma_u.
$$

The limit end-use inflow shares are the end-use shares of the stock inflow in the saturation limit; weighted with the lifetimes of the end-use categories and normalized to sum to one, they give the end-use shares of the stock. For plastics, \(\alpha_u\) is additionally multiplied by a time-dependent factor (see the [plastics page](plastics.md#in-use-stock)). The per-capita historical stocks \(h_{r,u}(t)\) for each region and end-use category (as calculated from the historical MFA) are normalized by this end-use-specific saturation level \(\alpha_u\) to obtain the normalized historical stocks \(\tilde{h}_{r,u}(t) = h_{r,u}(t) / \alpha_u\).

The predictor \(x_r(t)\) is the standardized base-10 logarithm of the GDP per capita of region \(r\) (strictly speaking, the GDP per capita is divided by 1 USD/cap to make it unitless before taking the logarithm): the mean over all regions and years is subtracted, and the result is divided by \(\log_{10}(10^5) - \log_{10}(10^3) = 2\). GDP per capita is accumulated over time, i.e., the maximum of all previous years is used, to prevent stocks from shrinking in times of decreasing GDP per capita.

### Step 1: Common regression

The regression of the two remaining free parameters of the logistic function (growth rate, setting the curve steepness, and horizontal offset, shifting it along the GDP axis) is applied separately by end-use category, but jointly for all regions. It is shown as the blue line in Figure 2.

#### Equations

We first calculate the common regression for normalized per-capita in-use stocks \(f^{(1)}_{r,u}(t)\) (where the superscript \((1)\) indicates Step 1 of the stock extrapolation procedure) using

$$
f^{(1)}_{r,u}(t) = \tilde{L}\left(\hat{\varphi}^{(1)}_u, x_r(t)\right),
$$

where \(x_r(t)\) is the predictor defined above, and

$$
\hat{\varphi}^{(1)}_u = \arg\min_{\varphi} \sum_{t,r} \left( w_r(t) \left( \tilde{L}\left(\varphi, x_r(t)\right) - \tilde{h}_{r,u}(t) \right) \right)^2
$$

are the reduced parameters minimizing the \(L^2\)-distance from the historical stocks, with GDP shares \(w_r(t)\) as region weights. The sum runs over all historical years and regions. The growth rate is constrained to be non-negative.

### Step 2: Regional adaptation

The parameters of the logistic function (saturation level, growth rate and offset) are altered regionally, to ensure consistency with historical trends, while still using knowledge about historically observed relationships of material stocks over GDP per capita. The adapted parameters are obtained by minimizing a penalty function over the adapted parameters, including penalty terms for (1) deviations of the parameters from the common regression, (2) deviations of the logistic function with the adapted parameters from recent historical data and its growth trend. The optimization results in an adapted logistic function for each region and end-use category (orange line in Figure 2), which balances similarity to inter-regional data and continuation of regional historical trends.

#### Equations

In this step, we vary the parameter set from Step 1 by region. This step aims to balance continuation of historical in-use stock development trends with limited deviation from the common regression in Step 1.

To this end, we define the regional curve

$$
f^{(2)}_{r,u}(t) = L\left(\hat{p}^{(2)}_{r,u}, x_r(t)\right)
$$

with the region-specific parameter set \(\hat{p}^{(2)}_{r,u}\). Note that we allow deviating saturation levels \(\hat{\alpha}^{(2)}_{r,u} \neq 1\), so we now use the full logistic function \(L\) with parameter vector \(p\). We obtain \(\hat{p}^{(2)}_{r,u}\) from the minimization

$$
\hat{p}^{(2)}_{r,u} = \arg\min_{p} \left( W_{T_a} T_a(p) + W_{T_r} T_r(p) + W_{T_d} T_d(p) + W_{D_\alpha} D_\alpha(p) + W_{D_\beta} D_\beta(p) + W_{D_\gamma} D_\gamma(p) \right),
$$

where \(T_a\), \(T_r\), \(T_d\), \(D_\alpha\), \(D_\beta\), and \(D_\gamma\) are penalty functions, and \(W_i\) the corresponding weights.

The terms

$$
T_a(p) = \left( L(p, x_r(t_0)) - \tilde{h}_{r,u}(t_0) \right)^2,
\qquad
T_r(p) = \left( \frac{L(p, x_r(t_0)) - \tilde{h}_{r,u}(t_0)}{\tilde{h}_{r,u}(t_0)} \right)^2,
\qquad
T_d(p) = \left( \frac{\Delta L(p, x_r)}{\Delta t} - \frac{\Delta \tilde{h}_{r,u}}{\Delta t} \right)^2
$$

all penalize deviations of the regionally adapted function from the normalized historical in-use stocks \(\tilde{h}_{r,u}\) at the last historical time step \(t_0\). In particular, the terms \(T_a\) and \(T_r\) penalize absolute and relative deviations of the function value, whereas \(T_d\) penalizes deviations of the slope with respect to time. The slope of the historical stock is its mean slope over the last 10 historical years, and the slope of the fitted function is its mean slope over the first 10 future years. The slope is taken with respect to time, not with respect to GDP per capita, to avoid numerical issues in case of stagnating or declining historical GDP per capita.

On the other hand, the terms

$$
D_\alpha(p) = (\alpha - 1)^2,
\qquad
D_\beta(p) = \left(\beta - \hat{\beta}^{(1)}_u\right)^2,
\qquad
D_\gamma(p) = \left(\gamma - \hat{\gamma}^{(1)}_u\right)^2
$$

penalize deviations of the parameters \(\alpha\), \(\beta\), and \(\gamma\) from the parameters of the common regression \(\hat{\varphi}^{(1)}_u = \left(\hat{\beta}^{(1)}_u, \hat{\gamma}^{(1)}_u\right)\).

The weights of these terms are chosen empirically to achieve a good trade-off and are the same for all materials. Their values are

$$
W_{T_a} = 20, \quad W_{T_r} = 1, \quad W_{T_d} = 4000\,\mathrm{yr}^2, \quad W_{D_\alpha} = 10, \quad W_{D_\beta} = 7.5, \quad W_{D_\gamma} = 0.025.
$$

As in Step 1, the growth rate is constrained to be non-negative, so the regional curves do not decrease with growing GDP per capita. Since the saturation level is penalized for deviating from the common value, regional disparities in per-capita in-use stocks narrow over time.

After this step, the regional curves are multiplied by the scenario parameter `stock_factor`, which allows scenarios with lower or higher stocks than in the baseline.

### Step 3: Transition smoothing

Since differences from historical data are a soft criterion in the regional adaptation step, the adapted logistic curves may differ slightly from most recent historical data points both in terms of absolute stock values and growth rates. A smooth transition from historical data to the regressed future trajectories (green line in Figure 2) is therefore applied. The growth rate of the latest historical stock is also taken into consideration, to avoid jumps in stock inflow and, consequently, production. After running the stock-driven dynamic stock model, the same transition smoothing is applied to the stock inflows, followed by an inflow-driven run of the dynamic stock model.

#### Equations

Since Step 2 does not guarantee an exact match of value and derivative to historical data, a blending procedure from historical data \(\tilde{h}_{r,u}(t)\) to the logistic curve \(f^{(2)}_{r,u}(t)\) is performed.

The same procedure is later also applied to in-use stock inflows (see [In-use stock inflow smoothing](#in-use-stock-inflow-smoothing)) and to trade (see [Transition smoothing](#transition-smoothing)). It is therefore described in a generic notation, applied separately to each region and category: \(h(t)\) denotes the historical data up to the last historical year \(t_0\), the target value is labeled \(s(t)\) (\(s\) as in "set point", another term for target in this context), and the smoothed transition is labeled \(y(t)\). One or two dots denote first and second time derivatives \(\dot{y}(t) = \frac{dy}{dt}\) and \(\ddot{y}(t) = \frac{d^2 y}{dt^2}\).

For the stocks, this notation means that \(h(t) = \tilde{h}_{r,u}(t)\), \(s(t) = f^{(2)}_{r,u}(t)\), and \(y(t) = f^{(3)}_{r,u}(t)\).

The blending procedure is carried out in the time domain. The smoothed function \(y(t)\) is obtained by solving an initial value problem (a differential equation) with initial conditions \(y(t_0) = h(t_0)\) and \(\dot{y}(t_0) = v_0\), where the initial slope \(v_0\) is estimated from the recent historical trend. Its second derivative is controlled as described below, and its function value and first derivative are determined by time integration.

The second derivative is determined to drive the smoothed function \(y(t)\) towards its target \(s(t)\). To this end, a critically damped PD controller is used, which means that the second derivative has two terms: one is proportional to the difference in the function value (the "P" in "PD", as in "proportional"), whereas the other is proportional to the difference in the derivative (the "D" in "PD", as in "derivative").

The resulting differential equation then reads

$$
\ddot{y}(t) = -2k \left( \dot{y}(t) - \dot{s}(t^*) \right) - k^2 \left( y(t) - s(t) \right).
$$

The constant \(k\) is a damping factor which determines the convergence speed. It is set such that in a static problem with \(\dot{s}(t) = 0\) and \(\dot{y}(t_0) = 0\), the difference \(y(t) - s(t)\) is reduced by 95 % within a pre-defined approaching time \(\tau\), which gives \(k = 4.74 / \tau\). The approaching time is chosen between 30 and 65 years (see below). The asterisk \(t^*\) is part of a look-ahead modification described below.

The differential equation is solved with a semi-implicit (symplectic) Euler scheme, that is by starting at \(t = t_0\) and executing the following three assignments year by year:

$$
\begin{aligned}
\ddot{y}(t) &= -2k \left( \dot{y}(t) - \dot{s}\left((t + \Delta t)^*\right) \right) - k^2 \left( y(t) - s(t + \Delta t) \right), \\
\dot{y}(t + \Delta t) &= \dot{y}(t) + \ddot{y}(t) \, \Delta t, \\
y_p(t + \Delta t) &= y(t) + \dot{y}(t + \Delta t) \, \Delta t.
\end{aligned}
$$

Here, \(\Delta t\) is the time step width, one year in this case. The target and its derivative are evaluated at the end of the time step. The value \(y_p(t)\) is the preliminary smoothed function. The actual smoothed function \(y(t)\) is finally obtained through the nudging procedure

$$
y(t + \Delta t) = \theta(t + \Delta t) \, s(t + \Delta t) + \left(1 - \theta(t + \Delta t)\right) y_p(t + \Delta t)
$$

with the nudging factor

$$
\theta(t) = 1 - \exp\left(-\rho(t) \, \Delta t\right),
\qquad
\rho(t) = \frac{\lambda}{\tau} \left( \frac{t - t_0}{\tau} \right)^2.
$$

The nudging rate \(\rho(t)\) increases over time to accelerate the complete convergence of the smoothed function to the target function. The coefficient \(\lambda = 3 \ln 20\) is chosen such that the nudging alone would reduce the difference \(y(t) - s(t)\) by 95 % within \(\tau\). In control theory, an integration term is often added to the PD controller to achieve complete convergence, making it a PID controller. In the present case, this led to oscillations in the smoothed function, which is why a nudging procedure was used instead.

Since the set point \(s(t)\) is known a priori for all years, its future development over time can be used by the algorithm. In particular, the derivative \(\dot{s}\) is evaluated at a later time than \(t\), i.e., at \(t^* = t + c(t)\), where the look-ahead \(c(t)\) decreases linearly from five years to zero within \(\tau / 2\). This lessens overshoots of the smoothed function if the target function nears saturation.

For the in-use stocks, the approaching time is \(\tau = 50\) years. The initial slope \(v_0\) is the slope of a linear fit over the last \(n\) historical years, where \(n\) depends on the mean lifetime of the end-use category: it decreases from 10 years for lifetimes of 3 years or less to 1 year for lifetimes of 30 years or more, interpolated over the logarithm of the lifetime.

### Denormalization

Finally, the smoothed normalized per-capita stocks \(f^{(3)}_{r,u}(t)\) are multiplied with the end-use-specific saturation level \(\alpha_u\) and with the population of region \(r\) to obtain the in-use stock extrapolation for each region and end-use category.

### In-use stock inflow smoothing

The in-use stock inflow is first computed from the extrapolated stock with a stock-driven dynamic stock model. As this can cause abrupt changes of the inflow at \(t_0\), the transition smoothing of [Step 3](#step-3-transition-smoothing) is applied to the inflow, with \(h(t)\) the historical inflow, \(s(t)\) the inflow from the stock-driven model, and \(y(t)\) the smoothed inflow. Negative values of the smoothed inflow are set to zero, and the in-use stock is recomputed from the smoothed inflow with an inflow-driven dynamic stock model. The resulting stock therefore deviates slightly from the stock extrapolation.

For the inflow, the approaching time is set with the scenario parameter `flow_approaching_time` (default: 65 years), and the initial slope is determined by a weighted linear regression over the most recent historical years, with weights increasing linearly towards the last historical year. The number of years is set with the scenario parameter `n_trend_years` (default: 12). For China, where steel and cement demand recently peaked, the default scenarios use an approaching time of 30 years and a trend of 2 years for steel and cement.

## Trade

REMIND-MFA represents trade through markets at different stages of each material's supply chain, e.g. raw materials, end-use products, and scrap or waste. Bilateral trade is not represented; only aggregate imports and exports are tracked for each region, but not the trade partners ("pool trade"). In the raw material and end-use product trade extrapolations, the respective future demand is prescribed, so that the resulting trade volumes only influence the regional distribution of production. For steel scrap trade, supply is prescribed instead. Plastic waste trade is not extrapolated, but set exogenously in the scenario definition.

For the extrapolation, in each trade market, the share of imports in a region's demand is kept constant in the future. In other words, imports are assumed to grow in proportion to demand. Similarly, the share of a region's production that is exported is kept constant, such that exports grow in proportion to production. Several modifications are made to this general rule to account for cases where it falls short, as described in the following.

For trade extrapolation, a heuristic was developed that produces plausible future scenarios. As a first step, trade flows of individual regions are extrapolated into the future separately. In a second step, imports and exports are corrected to achieve global market clearing.

In the following, an independent notation is used, such that symbols also occurring in [Stock extrapolation](#stock-extrapolation) do not denote the same variables.

### Regional extrapolation

Regionally, a trade market fulfils the mass balance

$$
p_r(t) + i_r(t) = e_r(t) + d_r(t),
$$

where \(p\) denotes local production, \(i\) denotes imports, \(e\) denotes exports, and \(d\) denotes local demand. Here, \(t\) is the year and \(r\) is the region.

In the future MFA, the production value chain from material production to end use is calculated backward, starting with end-use goods demand. This means that first, local demand for end-use products is given, and imports, exports, and local production of end-use products have to be calculated together to fulfil the mass balance. Similarly, after calculating local raw material demand from local production of end-use goods, this local demand is known for the raw material trade market as well, and imports, exports, and local production of raw materials have to be calculated together to fulfil the mass balance. For scrap or waste markets, on the other hand, supply is known (from the outflow of the in-use stock and collection rates). So for this stage, the local "production" is known, and imports, exports, and local "demand" have to be calculated together.

As reference values for the extrapolation, \(i_r(t_0)\), \(e_r(t_0)\), \(d_r(t_0)\), and \(p_r(t_0)\), a weighted average over the last five historical years is used, with weights increasing linearly towards the last historical year \(t_0\). This avoids extrapolating from a single year which might be an outlier.

### Basic scaling

Let us first consider the demand-driven case. Since imports and domestically produced goods are often treated as substitutes, it is a natural choice to keep the import share constant, i.e.

$$
\frac{i_r(t)}{d_r(t)} = \frac{i_r(t_0)}{d_r(t_0)},
$$

where \(t_0\) is the last historical time step. Similarly, the share of locally produced goods that is exported may stay approximately constant, which leads to the scaling

$$
\frac{e_r(t)}{p_r(t)} = \frac{e_r(t_0)}{p_r(t_0)}.
$$

### Scaling modification for increasing demand or production

In some lower-income regions, current demands are very low and are projected to grow by several orders of magnitude. In these regions, historical trade shares have limited predictive power for the future; future trade shares are therefore informed by a mix of regional and global historical shares.

#### Equations

An issue with this implementation is that regions with still very low GDP and therefore low domestic demand and production sometimes have high import and/or export shares, partly due to lacking domestic supply or demand and partly due to lacking data. We thus let the import and export shares of these regions converge toward the global average import and export shares at \(t_0\) if production or demand have very high relative increases.

This is achieved with the formula

$$
i_r(t) = d_r(t) \left( \frac{i_r(t_0)}{d_r(t_0)} \right)^{1-\alpha} \left( \frac{\sum_{r'} i_{r'}(t_0)}{\sum_{r'} d_{r'}(t_0)} \right)^{\alpha}
\qquad \text{for } d_r(t) \geq d_r(t_0),
$$

with a blending factor \(0 \leq \alpha \leq 1\), which is a function of the relative demand change, i.e., \(\alpha\left(d_r(t) / d_r(t_0)\right)\). In particular, we choose \(\alpha\) to be the quintic spline

$$
\alpha(\delta) = 6\delta^5 - 15\delta^4 + 10\delta^3,
$$

with \(\delta\) being the logarithm of the relative demand change, capped at one:

$$
\delta = \min\left(1, \log_{50}\frac{d_r(t)}{d_r(t_0)}\right).
$$

The global share thus fully replaces the local one at a 50-fold increase of demand. Similarly, exports are scaled as

$$
e_r(t) = p_r(t) \left( \frac{e_r(t_0)}{p_r(t_0)} \right)^{1-\alpha} \left( \frac{\sum_{r'} e_{r'}(t_0)}{\sum_{r'} p_{r'}(t_0)} \right)^{\alpha}
\qquad \text{for } p_r(t) \geq p_r(t_0),
$$

where \(\alpha\) is evaluated with the relative change of production, \(p_r(t) / p_r(t_0)\).

### Scaling modification for decreasing demand

Regions with shrinking demand and production often have existing written-off production facilities, such that they can be expected to produce at relatively low cost. In these regions, exports are therefore kept constant instead of declining in proportion to production. This modification mostly applies to cement and steel in China, where despite a declining demand, exports are not expected to decline.

#### Equations

For decreasing demand, a different phenomenon occurs: such regions have standing production capacity, which lowers production costs, and often protectionist policies to safeguard these capacities. We therefore assume that exports stay constant if production decreases, i.e.

$$
e_r(t) = e_r(t_0) \qquad \text{for } p_r(t) < p_r(t_0),
$$

while imports are still scaled proportionally with demand as in the basic scaling, i.e.

$$
i_r(t) = i_r(t_0) \frac{d_r(t)}{d_r(t_0)} \qquad \text{for } d_r(t) < d_r(t_0).
$$

More generally, exports are never reduced below their reference value \(e_r(t_0)\).

### Re-export trade

Some regions have exports exceeding their domestic production (or imports exceeding their domestic demand), for example because trade is bundled across several stages of the manufacturing process. This re-export ("stopover") trade, \(\max(0, e_r(t_0) - p_r(t_0))\), is subtracted from both the imports and the exports before the scaling, scaled with the global growth of demand (or supply), and added back to both flows afterwards.

### Solving for exports and production

Imports only depend on the known variable demand and can therefore be calculated directly. Exports, on the other hand, depend on production, which in turn is determined from the mass balance and thus depends on exports. This equation system is solved in a fixed-point iteration loop. This loop is initialized with constant exports, \(e_r(t) = e_r(t_0)\).

In every iteration, the mass balance is solved for \(p_r(t)\), after which the export scaling is evaluated for \(e_r(t)\). This updated \(e_r(t)\) is then used for the next iteration. Three iterations are used without a convergence criterion, which yields sufficient accuracy.

### Steel scrap trade

Steel scrap trade is calculated analogously to the other trade stages, with the difference that the roles of imports and exports as well as those of demand and production are flipped.

This means that exports are calculated first. They are still scaled with production (here, the domestic scrap supply), as in the basic scaling, and with the modification for increasing supply. Imports are scaled with demand, as in the basic scaling, with the modification for increasing demand. Imports and demand are then calculated concurrently with a fixed-point iteration.
The modification for decreasing values also applies with flipped roles: exports decline proportionally with decreasing supply, while imports do not decline below their reference value.

### Transition smoothing

The transition from recent historical to future trends of both imports and exports is smoothed using the same algorithm as for stocks and stock inflows, as described in [Step 3 of the stock extrapolation](#step-3-transition-smoothing).

#### Details

The transition smoothing of [Step 3 of the stock extrapolation](#step-3-transition-smoothing) is applied to the extrapolated imports \(i_r(t)\) and exports \(e_r(t)\) before global balancing. For each, \(h(t)\) is the historical trade flow, \(s(t)\) the extrapolated trade flow, and \(y(t)\) the smoothed trade flow. The approaching time is 65 years, and the initial slope is determined by a weighted linear regression over the last 12 historical years, as for the in-use stock inflow. Negative values of the smoothed trade flows are set to zero.

### Global balancing

After each region's future imports and exports are projected, they are summed globally. Both imports and exports are then scaled by a correction factor such that global imports equal global exports to fulfil the global mass balance.

#### Equations

Global market clearing prescribes that global exports equal global imports, i.e.

$$
\sum_r e_r(t) = \sum_r i_r(t).
$$

This condition is not necessarily fulfilled after the extrapolation step. Therefore, imports and exports are multiplied such that their global sums have the same common value \(g(t)\) (defined below), i.e.

$$
e_r(t) = \tilde{e}_r(t) \frac{g(t)}{\sum_{r'} \tilde{e}_{r'}(t)},
\qquad
i_r(t) = \tilde{i}_r(t) \frac{g(t)}{\sum_{r'} \tilde{i}_{r'}(t)}.
$$

Here, the tilde accent denotes values before the scaling step, and the apostrophe is only added to the summing index \(r'\) so as not to be confused with the equation index \(r\).

For future trades, the common value \(g(t)\) is determined as the harmonic mean of global imports and exports, i.e.

$$
g(t) = \frac{2}{1 / \sum_r \tilde{e}_r(t) + 1 / \sum_r \tilde{i}_r(t)}
\qquad \text{for } t > t_0.
$$

The above balancing is also performed for historical trades, as exogenous import and export data from the literature do not always sum to the same global values. For steel and plastics, it is assumed that trade volumes are rather under-reported than over-reported, such that the maximum is used for the global common sum instead, i.e.

$$
g(t) = \max\left( \sum_r \tilde{e}_r(t), \; \sum_r \tilde{i}_r(t) \right)
\qquad \text{for } t \leq t_0.
$$

For cement, historical trade is balanced to global imports.

### Scenario trade factor

After balancing, imports and exports are multiplied by the scenario parameter `trade_factor`. If the factor differs between regions, global imports and exports are no longer equal. Since trade requires both a buyer and a seller, the global trade is then limited to the smaller of both, and the flows of the larger side are scaled down proportionally. Finally, the net imports of each region are capped at its domestic demand (for scrap trade, the net exports at the domestic supply), so that no domestic flow becomes negative.

### Trade adjustments

Exogenous trade data are not always consistent with exogenous production and demand data, and extrapolated trade does not account for how much secondary material a region can use. Without correction, this can result in negative flows or unused secondary material. The following mechanisms prevent this.

**Trade capping.** In historical years, the net exports of a region are limited to its domestic supply, e.g., net steel exports to domestic steel production. This is applied to the steel and manufactured products trade of steel, the primary and manufactured products trade of plastics, and the cement trade. Gross exports may still exceed supply if they are covered by imports, which represents re-export trade. Net exports are evaluated per category, since net imports of one category cannot be re-exported as another category. Where the limit is exceeded, exports are reduced accordingly. This violates global market clearing, which is restored by global balancing, where only the opposite trade flows of the unaffected regions are scaled. As this may partially reintroduce the excess, capping and balancing are iterated until convergence.
Analogously, historical net imports are limited to domestic demand for clinker trade (cement) and primary plastics trade. For plastics, the excess net imports of a polymer are first reassigned to other polymers of the same polymer type, as far as their demand allows; only the remainder is removed.
The same procedure is applied to future steel scrap trade: the net scrap imports of a region are limited to the amount that its scrap-based steel production can use in addition to domestic scrap. Scrap that is not imported remains in the exporting regions.

**Surplus redistribution.** In future years, some regions have more secondary material than they can use domestically, while others could use more. This surplus is redistributed with an auxiliary trade: regions export their surplus and import up to their remaining capacity, and both are scaled to the smaller of the two global sums. This applies to steel scrap exceeding the maximum scrap input to steel production, where the auxiliary trade is added to the extrapolated scrap trade. For plastics, it applies to mechanically recycled polymers and chemically recycled feedstock, each with its own auxiliary trade market.

**Trade-adjusted end-use shares.** Historical inflows into the in-use stock are disaggregated into end-use categories with exogenous end-use shares. This is applied to steel (by end use) and plastics (by end use and polymer). The inflow of each category consists of domestic manufacturing and net imports of manufactured goods. If the net imports of one category exceed the inflow given by its end-use share, domestic manufacturing of this category would become negative. In this case, the inflow of the category is set to its net imports instead. The resulting surplus is compensated by reducing the domestic manufacturing of the remaining categories proportionally. Total inflow is thereby conserved, and the end-use shares deviate from the exogenous values only where necessary.

### Price-sensitive trade

An early version of a price-sensitive trade module is implemented in `remind_mfa/common/price_driven_trade.py`, but is currently not used in any material model. It is based on a logistic discrete-choice model, with the choices of imports from different regions or domestic production. The model reacts to temporally changing supply curves (i.e., price structures) in different regions by adjusting trade shares, but never fully chooses only one option, which corresponds to patterns seen in practice due to the heterogeneity of traded products. A more elaborate trade model, such as one based on regional production cost trajectories, requires model components beyond MFA; an Armington trade model coupled to REMIND-MFA is under development.
