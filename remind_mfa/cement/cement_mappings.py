from remind_mfa.common.common_mappings import CommonDisplayNames, EndUseSectors


class CementDisplayNames(CommonDisplayNames):
    _own_mapping = {
        "sysenv": "System Environment",
        "clinker_production": "Clinker Production",
        "cement_production": "Cement Production",
        "construction": "Construction",
        "use": "Use Phase",
        "hibernating": "Hibernating Stock",
        "eol_management": "End-of-Life<br>Management",
        "reuse": "Reuse",
        "eol_waste": "End-of-Life<br>Waste",
        "losses": "Losses",
        "atmosphere": "Atmosphere",
        "carbonation": "Carbonation",
        "clinker_market": "Clinker Market",
        "cement_market": "Cement Market",
    }


class CementEndUseSectors(EndUseSectors):
    end_use_to_sector = {
        "Residential": "Construction",
        "Commercial": "Construction",
        "Industrial": "Construction",
        "Civil Engineering": "Construction",
    }
