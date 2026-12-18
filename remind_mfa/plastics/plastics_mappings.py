from remind_mfa.common.common_mappings import CommonDisplayNames, EndUseSectors


class PlasticsDisplayNames(CommonDisplayNames):
    _own_mapping = {
        "sysenv": "System<br>environment",
        "feedfoss": "Feedstock supply<br>(fossil)",
        "feedbio": "Feedstock supply<br>(biomass)",
        "feeddaccu": "Feedstock supply<br>(DACCU)",
        "feedccu": "Feedstock supply<br>(CCU)",
        "hvc_production": "HVC production",
        "c4_production": "C4 production",
        "other_reactants": "Other reactants",
        "polymerization": "Polymerization",
        "losses": "Losses",
        "processing": "Processing",
        "manufacturing": "Manufacturing",
        "reclmech": "Mechanical<br>recycling",
        "reclchem": "Chemical<br>recycling",
        "use": "Use phase",
        "eol_management": "End-of-life<br>management",
        "reuse": "Reuse",
        "sorting": "Sorting",
        "mismanaged": "Uncollected",
        "incineration": "Incineration",
        "landfill": "Landfilled",
        "uncontrolled": "Uncontrolled",
        "emission": "Emissions",
        "captured": "Captured",
        "atmosphere": "Atmosphere",
        "waste_market": "Waste market",
        "primary_market": "Primary market",
        "manufactured_products_market": "Manufactured products market",
        "imports": "Imports",
        "exports": "Exports",
        "aux_recyclate_market": "Auxiliary recyclate trade",
        "aux_recl_feedstock_market": "Auxiliary recycled feedstock trade",
    }


class PlasticsEndUseSectors(EndUseSectors):
    end_use_to_sector = {
        "Buildings & Construction": "Construction",
        "Transportation": "Transport",
        "Industrial Machinery": "Machinery",
        "Packaging": "Products",
        "Electrical/Electronics": "Products",
        "Consumer & Institutional": "Products",
        "Textile sector": "Products",
        "Others": "Products",
    }
