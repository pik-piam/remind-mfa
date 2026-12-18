from remind_mfa.common.common_mappings import CommonDisplayNames, EndUseSectors


class SteelDisplayNames(CommonDisplayNames):
    _own_mapping = {
        "sysenv": "System environment",
        "losses": "Losses",
        "imports": "Imports",
        "exports": "Exports",
        "extraction": "Ore<br>Extraction",
        "steel_production_ore_based": "Production<br>from Ores",
        "steel_production_scrap_based": "Production<br>from Scrap",
        "forming": "Forming",
        "steel_market": "Steel<br>Market",
        "manufacturing": "Manufacturing",
        "manufactured_products_market": "Manufactured<br>Product Market",
        "use": "Use Phase",
        "hibernating": "Hibernating<br>stocks",
        "eol_management": "End-of-Life<br>Management",
        "reuse": "Reuse",
        "eol_waste": "End-of-Life<br>Waste",
        "scrap_market": "Old Scrap<br>Market",
        "scrap_pool": "Scrap<br>Pool",
        "excess_scrap": "Excess<br>Scrap",
        "manufactured_products": "Manufactured<br>Products",
        "scrap": "Scrap",
    }


class SteelEndUseSectors(EndUseSectors):
    end_use_to_sector = {
        "Buildings": "Construction",
        "Infrastructure": "Construction",
        "Machinery": "Machinery",
        "Products": "Products",
        "Automotive": "Transport",
        "Other Transport": "Transport",
    }
