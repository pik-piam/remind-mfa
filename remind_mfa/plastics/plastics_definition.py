import flodym as fd

from remind_mfa.common.common_definition import (
    ExtrapolationDefinition,
    RemindMFADefinition,
    open_gem_parameters,
    trade_parameters_read_from_data,
)
from remind_mfa.plastics.plastics_config import PlasticsCfg
from remind_mfa.common.common_definition import RemindMFAParameterDefinition
from remind_mfa.common.trade import TradeDefinition


def get_plastics_definition(cfg: PlasticsCfg, historical: bool) -> RemindMFADefinition:

    dimensions = [
        fd.DimensionDefinition(name="Time", dim_letter="t", dtype=int),
        fd.DimensionDefinition(name="Historical Time", dim_letter="h", dtype=int),
        fd.DimensionDefinition(name="Region", dim_letter="r", dtype=str),
        fd.DimensionDefinition(name="Element", dim_letter="e", dtype=str),
        fd.DimensionDefinition(name="Polymer", dim_letter="p", dtype=str),
        fd.DimensionDefinition(name="Polymer Type", dim_letter="P", dtype=str),
        fd.DimensionDefinition(name="End Use", dim_letter="u", dtype=str),
        fd.DimensionDefinition(name="EU-MFA_Good", dim_letter="f", dtype=str),
        fd.DimensionDefinition(name="EU-MFA_Material", dim_letter="n", dtype=str),
        fd.DimensionDefinition(name="EU-MFA_Time", dim_letter="v", dtype=int),
        fd.DimensionDefinition(name="Driver Scenario", dim_letter="S", dtype=str),
    ]

    if historical:
        processes = [
            "sysenv",
            "polymerization",
            "primary_market",
            "manufacturing",
            "manufactured_products_market",
            "use",
        ]
    else:
        processes = [
            "sysenv",
            "feedfoss",
            "feedbio",
            "feeddaccu",
            "feedccu",
            "hvc_production",
            "c4_production",
            "polymerization",
            "primary_market",
            "manufacturing",
            "manufactured_products_market",
            "use",
            "eol_management",
            "reuse",
            "waste_market",
            "reclmech",
            "reclchem",
            "incineration",
            "landfill",
            "sorting",
            "mismanaged",
            "uncontrolled",
            "emission",
            "captured",
            "atmosphere",
            "other_reactants",
            "losses",
            "aux_recyclate_market",
            "aux_recl_feedstock_market",
            "imports",
            "exports",
        ]

    # fmt: off
    if historical:
        # names are auto-generated, see Flow class documentation
        flows = [
            fd.FlowDefinition(from_process="sysenv", to_process="polymerization", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="polymerization", to_process="primary_market", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="primary_market", to_process="manufacturing", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="primary_market", to_process="sysenv", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="sysenv", to_process="primary_market", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="manufacturing", to_process="manufactured_products_market", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="manufactured_products_market", to_process="use", dim_letters=("h", "r", "P", "p", "u")),
            fd.FlowDefinition(from_process="manufactured_products_market", to_process="sysenv", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="sysenv", to_process="manufactured_products_market", dim_letters=("h", "r", "P")),
            fd.FlowDefinition(from_process="use", to_process="sysenv", dim_letters=("h", "r", "u")),
        ]
    else:
        flows = [
            # sysenv
            fd.FlowDefinition(from_process="sysenv", to_process="feedfoss", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="sysenv", to_process="feedccu", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="exports", to_process="sysenv", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="sysenv", to_process="imports", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="sysenv", to_process="c4_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="sysenv", to_process="other_reactants", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="losses", to_process="sysenv", dim_letters=("t","e","r")),
            # monomer stages
            fd.FlowDefinition(from_process="atmosphere", to_process="feedbio", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="atmosphere", to_process="feeddaccu", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="feedfoss", to_process="hvc_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="feedbio", to_process="hvc_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="feeddaccu", to_process="hvc_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="feedccu", to_process="hvc_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="hvc_production", to_process="polymerization", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="c4_production", to_process="polymerization", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="other_reactants", to_process="polymerization", dim_letters=("t","e","r")),
            # primary stages
            fd.FlowDefinition(from_process="polymerization", to_process="primary_market", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="polymerization", to_process="losses", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="primary_market", to_process="manufacturing", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="primary_market", to_process="exports", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="imports", to_process="primary_market", dim_letters=("t","e","r","p")),
            # manufacturing stages
            fd.FlowDefinition(from_process="manufacturing", to_process="manufactured_products_market", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="manufactured_products_market", to_process="use", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="manufactured_products_market", to_process="exports", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="imports", to_process="manufactured_products_market", dim_letters=("t","e","r","p","u")),
            # use stage
            fd.FlowDefinition(from_process="use", to_process="eol_management", dim_letters=("t","e","r","p","u")),
            # end-of-life stages
            fd.FlowDefinition(from_process="eol_management", to_process="reuse", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="reuse", to_process="use", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="eol_management", to_process="sorting", dim_letters=("t","e","r","p","u")),
            fd.FlowDefinition(from_process="eol_management", to_process="mismanaged", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="sorting", to_process="reclmech", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="sorting", to_process="reclchem", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="sorting", to_process="landfill", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="sorting", to_process="incineration", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="mismanaged", to_process="uncontrolled", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="reclmech", to_process="aux_recyclate_market", dim_letters=("t","e","r", "p")),
            fd.FlowDefinition(from_process="aux_recyclate_market", to_process="primary_market", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="reclchem", to_process="aux_recl_feedstock_market", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="aux_recl_feedstock_market", to_process="hvc_production", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="reclchem", to_process="emission", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="reclmech", to_process="uncontrolled", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="reclmech", to_process="incineration", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="incineration", to_process="emission", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="emission", to_process="captured", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="emission", to_process="atmosphere", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="captured", to_process="feedccu", dim_letters=("t","e","r")),
            # waste trade
            fd.FlowDefinition(from_process="waste_market", to_process="sorting", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="sorting", to_process="waste_market", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="waste_market", to_process="exports", dim_letters=("t","e","r","p")),
            fd.FlowDefinition(from_process="imports", to_process="waste_market", dim_letters=("t","e","r","p")),
            # recyclate trade (redistributes mechanical-recycling surplus between regions)
            fd.FlowDefinition(from_process="aux_recyclate_market", to_process="exports", dim_letters=("t","e","r", "p")),
            fd.FlowDefinition(from_process="imports", to_process="aux_recyclate_market", dim_letters=("t","e","r","p")),
            # recycled-feedstock trade (redistributes chemical-recycling surplus between regions)
            fd.FlowDefinition(from_process="aux_recl_feedstock_market", to_process="exports", dim_letters=("t","e","r")),
            fd.FlowDefinition(from_process="imports", to_process="aux_recl_feedstock_market", dim_letters=("t","e","r")),

        ]
    # fmt: on

    if historical:
        stocks = [
            fd.StockDefinition(
                name="use",
                process="use",
                dim_letters=("h", "r", "u"),
                subclass=fd.InflowDrivenDSM,
                lifetime_model_class=cfg.model_switches.lifetime_model,
                time_letter="h",
            ),
        ]
    else:
        stocks = [
            fd.StockDefinition(
                name="use_dsm",
                dim_letters=("t", "r", "u"),
                subclass=fd.InflowDrivenDSM,
                lifetime_model_class=cfg.model_switches.lifetime_model,
            ),
            fd.StockDefinition(
                name="use",
                process="use",
                dim_letters=("t", "e", "r", "p", "u"),
                subclass=fd.InflowDrivenDSM,
                lifetime_model_class=cfg.model_switches.lifetime_model,
            ),
            fd.StockDefinition(
                name="atmospheric",
                process="atmosphere",
                dim_letters=("t", "e", "r"),
                subclass=fd.SimpleFlowDrivenStock,
            ),
            fd.StockDefinition(
                name="landfill",
                process="landfill",
                dim_letters=("t", "e", "r", "p"),
                subclass=fd.SimpleFlowDrivenStock,
            ),
            fd.StockDefinition(
                name="uncontrolled",
                process="uncontrolled",
                dim_letters=("t", "e", "r", "p"),
                subclass=fd.SimpleFlowDrivenStock,
            ),
        ]

    # fmt: off
    parameters = [
        # EOL rates
        RemindMFAParameterDefinition(name="collection_rate", dim_letters=("h", "r"),
                                     description="Collection rate of plastic waste",),
        RemindMFAParameterDefinition(name="mechanical_recycling_rate", dim_letters=("h", "r"),
                                     description="Mechanical recycling rate of collected waste",),
        RemindMFAParameterDefinition(name="chemical_recycling_rate", dim_letters=(),
                                     description="Chemical recycling rate of collected waste",),
        RemindMFAParameterDefinition(name="incineration_rate", dim_letters=("h", "r"),
                                     description="Incineration rate of collected waste",),
        # trade
        RemindMFAParameterDefinition(name="primary_imports", dim_letters=("h", "r", "P", "p"),
                                     description="Historical primary plastics imports",),
        RemindMFAParameterDefinition(name="primary_exports", dim_letters=("h", "r", "P", "p"),
                                     description="Historical primary plastics exports",),
        RemindMFAParameterDefinition(name="manufactured_products_imports", dim_letters=("h", "r", "P", "p", "u"),
                                     description="Historical manufactured products imports",),
        RemindMFAParameterDefinition(name="manufactured_products_exports", dim_letters=("h", "r", "P", "p", "u"),
                                     description="Historical manufactured products exports",),
        RemindMFAParameterDefinition(name="waste_imports", dim_letters=("h", "r", "P", "p"),
                                     description="Historical plastic waste imports",),
        RemindMFAParameterDefinition(name="waste_exports", dim_letters=("h", "r", "P", "p"),
                                     description="Historical plastic waste exports",),
        # renewable production rates
        RemindMFAParameterDefinition(name="bio_production_rate", dim_letters=(),
                                     description="Share of primary HVC production from bio-based feedstock",),
        RemindMFAParameterDefinition(name="daccu_production_rate", dim_letters=(),
                                     description="Share of primary HVC production from DACCU feedstock",),
        # HVC and C4 production
        RemindMFAParameterDefinition(name="hvc_input_shares", dim_letters=("p", "e"),
                                     description="Share of HVC in total polymerization input",),
        RemindMFAParameterDefinition(name="c4_input_shares", dim_letters=("p", "e"),
                                     description="Share of C4 in total polymerization input",),
        RemindMFAParameterDefinition(name="polymerization_yield", dim_letters=("p",),
                                     description="Polymerization yield",),
        # recycling losses
        RemindMFAParameterDefinition(name="mechanical_recycling_yield", dim_letters=(),
                                     description="Yield of mechanical recycling",),
        RemindMFAParameterDefinition(name="reclmech_loss_uncontrolled_rate", dim_letters=(),
                                     description="Share of mechanical recycling losses to uncontrolled disposal",),
        RemindMFAParameterDefinition(name="chemical_recycling_yield", dim_letters=(),
                                     description="Yield of chemical recycling",),
        # other
        RemindMFAParameterDefinition(name="emission_capture_rate", dim_letters=(),
                                     description="Share of carbon emissions from incineration and chemical recycling that is captured",),
        RemindMFAParameterDefinition(name="carbon_content_polymers", dim_letters=("e", "p"),
                                     description="Mass share of each element (carbon, other) in each polymer",),
        # for in-use stock
        RemindMFAParameterDefinition(name="production", dim_letters=("h", "r", "P"),
                                     description="Historical plastic production, differentiated by polymer type (Fibre/Rubber/Plastics)",),
        RemindMFAParameterDefinition(name="end_use_polymer_split", dim_letters=("h", "r", "P", "p", "u"),
                                     description="Share of each polymer and end-use within total Fibre/Rubber/Plastics apparent consumption per region",),
        RemindMFAParameterDefinition(name="lifetime_mean", dim_letters=("u",),
                                     description="Mean lifetime of final products",),
        RemindMFAParameterDefinition(name="lifetime_std", dim_letters=("u",),
                                     description="Standard deviation of lifetime",),
        RemindMFAParameterDefinition(name="population", dim_letters=("t", "r", "S"),
                                     description="Population",),
        RemindMFAParameterDefinition(name="gdppc", dim_letters=("t", "r", "S"),
                                     description="GDP per capita",),
        # for TRANSIENCE: output parameters from other MIC3 models
        RemindMFAParameterDefinition(name="stock_inflow_EU-MFA", dim_letters=("v", "r", "n", "f"),
                                     description="Stock inflow from EU-MFA",
                                     scenario_folder="transience",),
        RemindMFAParameterDefinition(name="stock_outflow_EU-MFA", dim_letters=("v", "r", "n", "f"),
                                     description="Stock outflow from EU-MFA",
                                     scenario_folder="transience",),
        RemindMFAParameterDefinition(name="collected_eol_EU-MFA", dim_letters=("v", "r", "n", "f"),
                                     description="Collected EOL plastics from EU-MFA",
                                     scenario_folder="transience",),
        RemindMFAParameterDefinition(name="sorted_eol_EU-MFA", dim_letters=("v", "r", "n", "f"),
                                     description="Sorted EOL plastics from EU-MFA",
                                     scenario_folder="transience",),
        RemindMFAParameterDefinition(name="recycled_eol_EU-MFA", dim_letters=("v", "r", "n", "f"),
                                     description="Recycled EOL plastics from EU-MFA",
                                     scenario_folder="transience",),
    ]
    # fmt: on

    if historical:
        trades = [
            TradeDefinition(name="primary", dim_letters=("h", "r", "P", "p")),
            TradeDefinition(name="manufactured_products", dim_letters=("h", "r", "P", "p", "u")),
        ]
    else:
        trades = [
            TradeDefinition(name="primary", dim_letters=("t", "r", "p")),
            TradeDefinition(name="manufactured_products", dim_letters=("t", "r", "p", "u")),
            TradeDefinition(name="waste", dim_letters=("t", "e", "r", "p")),
            TradeDefinition(name="aux_recyclate", dim_letters=("t", "e", "r", "p")),
            TradeDefinition(name="aux_recl_feedstock", dim_letters=("t", "e", "r")),
        ]
        parameters += trade_parameters_read_from_data(cfg, trades)
        parameters += open_gem_parameters(cfg)

    return RemindMFADefinition(
        dimensions=dimensions,
        processes=processes,
        flows=flows,
        stocks=stocks,
        parameters=parameters,
        trades=trades,
    )


# fmt: off
scenario_parameters = [
    ExtrapolationDefinition(name="waste_imports", dim_letters=("r",),
                            description="Plastic waste imports."),
    ExtrapolationDefinition(name="waste_exports", dim_letters=("r",),
                            description="Plastic waste exports."),
    ExtrapolationDefinition(name="collection_rate", dim_letters=("r",), blending_function="converge_quadratic",
                            description="Share of non-reused end-of-life plastics that is collected for sorting."),
    ExtrapolationDefinition(name="landfill_rate", dim_letters=("r",), blending_function="converge_quadratic",
                            description="Share of collected waste that is landfilled."),
    ExtrapolationDefinition(name="mechanical_recycling_rate", dim_letters=("r",), blending_function="converge_quadratic",
                            description="Share of collected waste sent for mechanical recycling."),
    ExtrapolationDefinition(name="chemical_recycling_rate", dim_letters=("r",), blending_function="hermite",
                            description="Share of collected waste sent for chemical recycling."),
    ExtrapolationDefinition(name="bio_production_rate", dim_letters=("r",), blending_function="hermite",
                            description="Share of primary HVC production from bio-based feedstock."),
    ExtrapolationDefinition(name="daccu_production_rate", dim_letters=("r",), blending_function="hermite",
                            description="Share of primary HVC production from DACCU feedstock."),
    ExtrapolationDefinition(name="emission_capture_rate", dim_letters=("r",),
                            description="Share of carbon emissions from incineration and chemical recycling that is captured."),
    ExtrapolationDefinition(name="polymer_shares_use_inflow",
                            description="Polymer shares of the in-use stock inflow; held at the last historical value."),
    ExtrapolationDefinition(name="reuse_share", dim_letters=("r", "u"), create_new=True,
                            description="Share of end-of-life products that is reused."),
]
# fmt: on
