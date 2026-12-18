# Scope

REMIND-MFA features models for three basic materials: plastics, steel, and cement. It projects future scenarios of the material cycles of these materials for the whole world.

The following description is adapted from Section 2.1 of the REMIND-MFA preprint ([Dürrwächter et al., 2026](https://doi.org/10.21203/rs.3.rs-11566180/v1), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

## Regional resolution

REMIND-MFA can be run with country-level resolution (249 countries) or arbitrary regional aggregations thereof. All input data is processed at country level and aggregated to the chosen regions based on a single mapping file (see [Input data](input_data.md)); the MFA itself is agnostic to the regional aggregation. The region mapping is selected with the configuration key `input.region_mapping`. Currently available are:

| Region mapping | Description |
|----------------|-------------|
| `h12` (default) | The 12-region aggregation of the REMIND integrated assessment model. Model results were validated at this level. |
| `eu21` | A variant of `h12` which further refines the two European regions, resulting in a total of 21 world regions. |
| `gtap155` | 155 regions based on the regions of the GTAP database [@GTAPregions], many of which are single countries. Each region lies within one `eu21` and one `h12` region. |
| `iso249` | Country-level resolution. Since input data availability is limited for some countries, results at this resolution should be used with caution. |

## Temporal resolution

REMIND-MFA runs with annual resolution. The future time horizon is set with the configuration key `model_switches.end_future`; the default is 2100, and the model can be extended to 2150 without additional effort.
The historical start year differs by material and is set to capture a good representation of the historical in-use stock build-up: for the older and more long-lived materials, cement and steel, it is 1880 and 1900, respectively, whereas for the more recent plastics with less long-lived stock, it is 1950. The last historical year depends on the available data. The default values are:

| Model | First historical year | Last historical year |
|-------|-----------------------|----------------------|
| Plastics | 1950 | 2024 |
| Steel | 1900 | 2022 |
| Cement | 1880 | 2025 |

They are set with the configuration keys `model_switches.start_historical` and `model_switches.end_historical` in the model-specific sections of `config/default.toml`.

## Other dimensions

Apart from the region and time dimensions, in-use stocks and adjacent flows are split by the category of end-use product they are contained in during use, such as vehicles or buildings. Further material-specific disaggregations are described on the pages of the [plastics](plastics.md), [steel](steel.md), and [cement](cement.md) models, such as polymer for plastics or the distinction between concrete and mortar for cement.

## Region definitions

The definitions of the REMIND 12 regions (`h12`) are given in the following table:

| Code | Name | Full list of countries |
|------|------|------------------------|
| CAZ | Canada, NZ, Australia | Canada, Australia, New Zealand, Heard & McDonald Islands, St. Pierre & Miquelon |
| CHA | China | China, Hong Kong, Macau, Taiwan |
| EUR | EU 28 | Aland Islands, Austria, Belgium, Bulgaria, Cyprus, Czechia, Germany, Denmark, Spain, Estonia, Finland, France, Faroe Islands, United Kingdom, Guernsey, Gibraltar, Greece, Croatia, Hungary, Isle of Man, Ireland, Italy, Jersey, Lithuania, Luxembourg, Latvia, Malta, Netherlands, Poland, Portugal, Romania, Slovakia, Slovenia, Sweden |
| IND | India | India |
| JPN | Japan | Japan |
| LAM | Latin America and the Caribbean | Aruba, Anguilla, Argentina, Antarctica, Antigua & Barbuda, Bonaire, Sint Eustatius & Saba, Bahamas, St. Barthélemy, Belize, Bermuda, Bolivia, Brazil, Barbados, Bouvet Island, Chile, Colombia, Costa Rica, Cuba, Curaçao, Cayman Islands, Dominica, Dominican Republic, Ecuador, Falkland Islands, Guadeloupe, Grenada, Guatemala, French Guiana, Guyana, Honduras, Haiti, Jamaica, St. Kitts & Nevis, St. Lucia, St. Martin (French part), Mexico, Montserrat, Martinique, Nicaragua, Panama, Peru, Puerto Rico, Paraguay, South Georgia & South Sandwich Islands, El Salvador, Suriname, Sint Maarten (Dutch part), Turks & Caicos Islands, Trinidad & Tobago, Uruguay, St. Vincent & Grenadines, Venezuela, British Virgin Islands, U.S. Virgin Islands |
| MEA | Middle East, North Africa, Central Asia | United Arab Emirates, Bahrain, Algeria, Egypt, Western Sahara, Iran, Iraq, Israel, Jordan, Kuwait, Lebanon, Libya, Morocco, Oman, Palestinian Territories, Qatar, Saudi Arabia, Sudan, Syria, Tunisia, Yemen |
| NEU | Non-EU28 Europe | Albania, Andorra, Bosnia & Herzegovina, Switzerland, Greenland, Iceland, Liechtenstein, Monaco, North Macedonia, Montenegro, Norway, Svalbard & Jan Mayen, San Marino, Serbia, Turkey, Vatican City |
| OAS | Other Asia | Afghanistan, American Samoa, French Southern Territories, Bangladesh, Brunei, Bhutan, Cocos (Keeling) Islands, Cook Islands, Christmas Island, Fiji, Micronesia (Federated States of), Guam, Indonesia, British Indian Ocean Territory, Cambodia, Kiribati, South Korea, Laos, Sri Lanka, Maldives, Marshall Islands, Myanmar (Burma), Mongolia, Northern Mariana Islands, Malaysia, New Caledonia, Norfolk Island, Niue, Nepal, Nauru, Pakistan, Pitcairn Islands, Philippines, Palau, Papua New Guinea, North Korea, French Polynesia, Singapore, Solomon Islands, Thailand, Tokelau, Timor-Leste, Tonga, Tuvalu, U.S. Minor Outlying Islands, Vietnam, Vanuatu, Wallis & Futuna, Samoa |
| REF | Countries from the Reforming Economies of the Former Soviet Union | Armenia, Azerbaijan, Belarus, Georgia, Kazakhstan, Kyrgyzstan, Moldova, Russia, Tajikistan, Turkmenistan, Ukraine, Uzbekistan |
| SSA | Sub-Saharan Africa | Angola, Benin, Botswana, Burkina Faso, Burundi, Cameroon, Cape Verde, Central African Republic, Chad, Comoros, Congo-Brazzaville, Congo-Kinshasa, Côte d'Ivoire, Djibouti, Equatorial Guinea, Eritrea, Eswatini, Ethiopia, Gabon, Gambia, Ghana, Guinea, Guinea-Bissau, Kenya, Lesotho, Liberia, Madagascar, Malawi, Mali, Mauritania, Mauritius, Mayotte, Mozambique, Namibia, Niger, Nigeria, Réunion, Rwanda, São Tomé & Príncipe, Senegal, Seychelles, Sierra Leone, Somalia, South Africa, South Sudan, St. Helena, Ascension & Tristan da Cunha, Tanzania, Togo, Uganda, Zambia, Zimbabwe |
| USA | USA | USA |

The 21-region variant (`eu21`) splits the European regions further:

| EU21 region | H12 region | Tentative meaning of name  | Full list of countries |
|-------------|------------|----------------------------|------------------------|
| DEU         | EUR        | Deutschland                | Germany |
| ECE         | EUR        | EU Central East            | Czech Republic, Estonia, Latvia, Lithuania, Poland, Slovakia |
| ECS         | EUR        | EU Central South           | Bulgaria, Croatia, Hungary, Romania, Slovenia |
| ENC         | EUR        | EU North                   | Aland Islands, Denmark, Faroe Islands, Finland, Sweden |
| ESC         | EUR        | EU Southern Center         | Cyprus, Greece, Italy, Malta |
| ESW         | EUR        | EU Southern West           | Portugal, Spain |
| EWN         | EUR        | EU Western North           | Austria, Belgium, Luxembourg, Netherlands |
| FRA         | EUR        | France                     | France |
| UKI         | EUR        | United Kingdom and Ireland | Gibraltar, Guernsey, Ireland, Isle of Man, Jersey, United Kingdom |
| NEN         | NEU        | Non-EU North               | Greenland, Iceland, Liechtenstein, Norway, Svalbard and Jan Mayen, Switzerland |
| NES         | NEU        | Non-EU South               | Albania, Andorra, Bosnia and Herzegovina, Holy See (Vatican City State), Macedonia, the former Yugoslav Republic of, Monaco, Montenegro, San Marino, Serbia, Turkey |
