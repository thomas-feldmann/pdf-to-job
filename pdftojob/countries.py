"""Countries for the search on job sites that list remote jobs. The phone apps carry copies of these tables."""
import re

REGIONS = {
    "Europe": "AL Albania|AD Andorra|AT Austria|BY Belarus|BE Belgium|BA Bosnia and Herzegovina|BG Bulgaria|HR Croatia|CY Cyprus|CZ Czechia|DK Denmark"
              "|EE Estonia|FI Finland|FR France|DE Germany|GI Gibraltar|GR Greece|HU Hungary|IS Iceland|IE Ireland|IT Italy|XK Kosovo|LV Latvia"
              "|LI Liechtenstein|LT Lithuania|LU Luxembourg|MT Malta|MD Moldova|MC Monaco|ME Montenegro|NL Netherlands|MK North Macedonia|NO Norway"
              "|PL Poland|PT Portugal|RO Romania|RU Russia|SM San Marino|RS Serbia|SK Slovakia|SI Slovenia|ES Spain|SE Sweden|CH Switzerland"
              "|UA Ukraine|GB United Kingdom",
    "Middle East": "BH Bahrain|IR Iran|IQ Iraq|IL Israel|JO Jordan|KW Kuwait|LB Lebanon|OM Oman|PS Palestine|QA Qatar|SA Saudi Arabia|SY Syria"
                   "|TR Turkey|AE United Arab Emirates|YE Yemen",
    "Africa": "DZ Algeria|AO Angola|BJ Benin|BW Botswana|BF Burkina Faso|BI Burundi|CM Cameroon|CV Cape Verde|CF Central African Republic|TD Chad"
              "|KM Comoros|CG Congo|CD Democratic Republic of the Congo|DJ Djibouti|EG Egypt|GQ Equatorial Guinea|ER Eritrea|SZ Eswatini|ET Ethiopia"
              "|GA Gabon|GM Gambia|GH Ghana|GN Guinea|GW Guinea-Bissau|CI Ivory Coast|KE Kenya|LS Lesotho|LR Liberia|LY Libya|MG Madagascar|MW Malawi"
              "|ML Mali|MR Mauritania|MU Mauritius|MA Morocco|MZ Mozambique|NA Namibia|NE Niger|NG Nigeria|RW Rwanda|ST Sao Tome and Principe|SN Senegal"
              "|SC Seychelles|SL Sierra Leone|SO Somalia|ZA South Africa|SS South Sudan|SD Sudan|TZ Tanzania|TG Togo|TN Tunisia|UG Uganda|ZM Zambia"
              "|ZW Zimbabwe",
    "Asia": "AF Afghanistan|AM Armenia|AZ Azerbaijan|BD Bangladesh|BT Bhutan|BN Brunei|KH Cambodia|CN China|GE Georgia|HK Hong Kong|IN India"
            "|ID Indonesia|JP Japan|KZ Kazakhstan|KG Kyrgyzstan|LA Laos|MO Macao|MY Malaysia|MV Maldives|MN Mongolia|MM Myanmar|NP Nepal|KP North Korea"
            "|PK Pakistan|PH Philippines|SG Singapore|KR South Korea|LK Sri Lanka|TW Taiwan|TJ Tajikistan|TH Thailand|TL Timor-Leste|TM Turkmenistan"
            "|UZ Uzbekistan|VN Vietnam",
    "Oceania": "AU Australia|FJ Fiji|KI Kiribati|MH Marshall Islands|FM Micronesia|NR Nauru|NZ New Zealand|PW Palau|PG Papua New Guinea|WS Samoa"
               "|SB Solomon Islands|TO Tonga|TV Tuvalu|VU Vanuatu",
    "North America": "CA Canada|US United States",
    "Latin America": "AG Antigua and Barbuda|AR Argentina|BS Bahamas|BB Barbados|BZ Belize|BO Bolivia|BR Brazil|CL Chile|CO Colombia|CR Costa Rica"
                     "|CU Cuba|DM Dominica|DO Dominican Republic|EC Ecuador|SV El Salvador|GD Grenada|GT Guatemala|GY Guyana|HT Haiti|HN Honduras"
                     "|JM Jamaica|MX Mexico|NI Nicaragua|PA Panama|PY Paraguay|PE Peru|PR Puerto Rico|KN Saint Kitts and Nevis|LC Saint Lucia"
                     "|VC Saint Vincent and the Grenadines|SR Suriname|TT Trinidad and Tobago|UY Uruguay|VE Venezuela",
}
COUNTRIES = {row[:2]: row[3:] for rows in REGIONS.values() for row in rows.split("|")}
CHOICES = sorted(COUNTRIES.items(), key=lambda row: row[1])
OF_REGION = {row[:2]: region for region, rows in REGIONS.items() for row in rows.split("|")}

# Other names of places in job ads. A place of its own, such as "US", must not match "us" in a sentence, so the case counts.
ANYWHERE = ("Worldwide", "Anywhere", "Global")
EU = "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split()
MORE_NAMES = {"US": ("US", "USA", "U.S."), "GB": ("UK", "U.K."), "AE": ("UAE",), "TR": ("Türkiye",), "CZ": ("Czech Republic",)}
MORE_REGIONS = {"Europe": ("EMEA",), "Middle East": ("EMEA",), "Africa": ("EMEA",), "Asia": ("APAC",), "Oceania": ("APAC", "Asia-Pacific"),
                "North America": ("Americas",), "Latin America": ("LATAM", "South America", "Americas")}

# Places that Jobicy can filter by. For other countries only jobs for anywhere are asked for.
JOBICY = {"US": "usa", "GB": "uk", "TR": "turkiye", "AE": "united-arab-emirates", **{code: COUNTRIES[code].lower().replace(" ", "-") for code in (
    "AR AU AT BE BR BG CA CN CR HR CY CZ DK EE FI FR DE GR HK HU IE IL IT JP LV LT MY MX NL NZ NO PH PL PT RO RS SG SK SI KR ES SE CH TH UA VN").split()}}


def names(code):
    region = OF_REGION[code]
    return [COUNTRIES[code], *MORE_NAMES.get(code, ()), region, *MORE_REGIONS[region], *(("EU", "European Union") if code in EU else ())]


def is_open(location, code):
    """Can somebody in this country take a remote job with this location? Without a country or a location the answer is yes."""
    if not code or not location.strip():
        return True
    has = lambda words, text: any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text) for w in words)  # noqa: E731
    without = re.findall(r"\((?:excluding|except|not) ([^)]*)\)", location)
    if any(has(names(code)[:1], part) for part in without):
        return False
    return has(names(code), location) or ("Anywhere in" not in location and has(ANYWHERE, location))
