"""Build the reservoir storage table (TWh per country) from data/raw and data/manual.

Run:
    python scripts/build_table.py

Output:
    results/storage_table.csv, one row per country, with every source next to the recommended value.
    results/hydro_capacities.csv, PyPSA-Eur's data/hydro_capacities.csv with E_store[TWh] replaced by
        the recommended value and a column E_store_source; the other columns are copied unchanged.

How the recommended value is chosen (the first rule that gives a value is used):
    1. a national figure (data/manual/national_storage.csv);
    2. a documented manual choice (data/manual/storage_choices.csv); this value is final;
    3. ENTSO-E PECD reservoir storage, if at least 0.05 TWh;
    4. the ENTSO-E figure quoted by Quaranta et al. 2024, if at least 0.05 TWh;
    5. the technical estimate of Quaranta et al. 2024;
    6. the JRC plant sum (reservoir plants only).
    Then, except for manual choices: if the highest weekly stored energy reported to ENTSO-E is above
    the chosen value, the highest stored energy is used instead, because a reservoir can never hold
    more than its capacity.

Scope:
    Pure pumped storage is left out of every source, because PyPSA-Eur models it separately (as PHS
    with its own max_hours), so it is not part of E_store.

The 0.2 TWh minimum in PyPSA-Eur:
    PyPSA-Eur does not use E_store from the file as it is. scripts/add_electricity.py first does
        e_target = hydro_stats["E_store[TWh]"].clip(lower=0.2) * 1e6
    so every value below 0.2 TWh, including 0, is raised to 0.2 TWh. The column pypsa_eur_used_TWh
    is the file value after this step: the storage PyPSA-Eur works with.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
MANUAL_DIR = ROOT / "data" / "manual"
RESULTS_DIR = ROOT / "results"

COUNTRY_NAMES = {
    "AL": "Albania", "AT": "Austria", "BA": "Bosnia and Herzegovina", "BE": "Belgium", "BG": "Bulgaria",
    "CH": "Switzerland", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "ES": "Spain",
    "FI": "Finland", "FR": "France", "GB": "United Kingdom", "GR": "Greece", "HR": "Croatia", "HU": "Hungary",
    "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "ME": "Montenegro",
    "MK": "North Macedonia", "NL": "Netherlands", "NO": "Norway", "PL": "Poland", "PT": "Portugal",
    "RO": "Romania", "RS": "Serbia", "SE": "Sweden", "SI": "Slovenia", "SK": "Slovakia", "XK": "Kosovo",
}

# Rules 3 and 4 only use a source if its value is at least this large.
MIN_SOURCE_TWH = 0.05

# The highest ENTSO-E stored energy only replaces the chosen value if it is larger by more than this,
# so that rounding differences do not change the source.
ROUNDING_TOLERANCE_TWH = 0.005

# PyPSA-Eur raises E_store below this to this value: E_store[TWh].clip(lower=0.2) in add_electricity.py.
PYPSA_EUR_MINIMUM_TWH = 0.2


# ---------------------------------------------------------------------------------------------------
# Loading the sources. Each function returns values per country (two-letter code) in TWh.
# ---------------------------------------------------------------------------------------------------

def load_pypsa_eur_file() -> pd.Series:
    """E_store[TWh] in PyPSA-Eur's data/hydro_capacities.csv."""
    file = pd.read_csv(RAW_DIR / "pypsa-eur_hydro_capacities.csv", index_col=0, comment="#")
    return file["E_store[TWh]"]


def load_pecd_reservoir() -> pd.Series:
    """ENTSO-E PECD storage of the type 'reservoir' (open-loop and closed-loop pumped storage are other types)."""
    pecd = pd.read_csv(RAW_DIR / "pecd_storage_GWh.csv")
    reservoir_GWh = pecd[pecd["type"] == "reservoir"].set_index("country")["storage_GWh"]
    return reservoir_GWh / 1e3


def load_quaranta() -> pd.DataFrame:
    """Quaranta et al. 2024, Table 4: their technical estimate and the ENTSO-E figure they quote."""
    quaranta = pd.read_csv(MANUAL_DIR / "quaranta2024_storage.csv", index_col="country")
    return pd.DataFrame({
        "technical_TWh": quaranta["reservoir_technical_GWh"] / 1e3,
        "entsoe_TWh": quaranta["entsoe_reported_GWh"] / 1e3,
    })


def load_jrc() -> pd.DataFrame:
    """JRC hydro-power-database, summed per country over the reservoir plants (type HDAM).

    Returns the storage (TWh) and the turbine capacity (GW) of the same plants.
    Pumped-storage plants (type HPHS) are all left out and treated as pure pumped storage: JRC lacks
    the pump capacity for many of them, so mixed and pure plants cannot be told apart reliably.
    """
    plants = pd.read_csv(RAW_DIR / "jrc-hydro-power-plant-database.csv")
    plants["country"] = plants["country_code"].replace({"EL": "GR", "UK": "GB"})

    reservoir_plants = plants[plants["type"] == "HDAM"]

    per_country = reservoir_plants.groupby("country")
    return pd.DataFrame({
        "storage_TWh": per_country["storage_capacity_MWh"].sum() / 1e6,
        "turbine_GW": per_country["installed_capacity_MW"].sum() / 1e3,
    })


def load_entsoe_highest_stored() -> pd.Series:
    """Highest weekly stored energy reported to ENTSO-E (Transparency 16.1.D), with manual corrections.

    The corrections in data/manual/entsoe_peak_overrides.csv replace reporting errors.
    """
    weekly = pd.read_csv(RAW_DIR / "entsoe_stored_energy_weekly.csv")
    highest = weekly.groupby("country")["stored_TWh"].max()
    corrections = pd.read_csv(MANUAL_DIR / "entsoe_peak_overrides.csv", index_col="country")["peak_TWh"]
    return corrections.combine_first(highest)


def value_for(series: pd.Series, country: str) -> float | None:
    """The value of one country as a float, or None if the source has no value for it."""
    value = series.get(country)
    if value is None or pd.isna(value):
        return None
    return float(value)


def is_at_least(value: float | None, minimum: float) -> bool:
    return value is not None and value >= minimum


# ---------------------------------------------------------------------------------------------------
# Choosing the recommended value
# ---------------------------------------------------------------------------------------------------

def choose_recommended(country: str, row: dict, national: pd.DataFrame,
                       manual_choices: pd.DataFrame) -> tuple[float | None, str]:
    """Recommended storage (TWh) and its basis for one country, following the rules at the top of this file.

    `row` holds the values of all sources for this country (the columns of the output table).
    """
    # Rule 1: national figure
    if country in national.index:
        recommended = float(national.at[country, "storage_TWh"])
        kind = national.at[country, "kind"]
        basis = "national operator" if kind == "national" else kind

    # Rule 2: manual choice; final, so the ENTSO-E check below is skipped
    elif country in manual_choices.index:
        return float(manual_choices.at[country, "storage_TWh"]), manual_choices.at[country, "basis"]

    # Rules 3 to 6: the first source that has a usable value
    elif is_at_least(row["pecd_reservoir_TWh"], MIN_SOURCE_TWH):
        recommended, basis = row["pecd_reservoir_TWh"], "ENTSO-E PECD"
    elif is_at_least(row["quaranta_entsoe_TWh"], MIN_SOURCE_TWH):
        recommended, basis = row["quaranta_entsoe_TWh"], "ENTSO-E via Quaranta et al."
    elif (row["quaranta_technical_TWh"] or 0) > 0:
        recommended, basis = row["quaranta_technical_TWh"], "Quaranta et al. technical"
    elif (row["jrc_plants_TWh"] or 0) > 0:
        recommended, basis = row["jrc_plants_TWh"], "JRC plant sum"
    else:
        return None, "no reference"

    # A reservoir can never hold more than its capacity, so a higher stored energy reported to ENTSO-E wins.
    highest_stored = row["entsoe_highest_stored_TWh"]
    if highest_stored is not None and highest_stored > recommended + ROUNDING_TOLERANCE_TWH:
        return highest_stored, f"highest stored (above {basis})"

    return recommended, basis


# ---------------------------------------------------------------------------------------------------
# The updated PyPSA-Eur file
# ---------------------------------------------------------------------------------------------------

# Source text for E_store_source, per basis (national figures use their own document instead)
SOURCE_BY_BASIS = {
    "ENTSO-E PECD": "ENTSO-E PECD hydro capacities, reservoir https://zenodo.org/records/3985078",
    "ENTSO-E via Quaranta et al.": "ENTSO-E figure quoted by Quaranta et al. 2024 https://doi.org/10.1016/j.est.2024.114431",
    "Quaranta et al. technical": "Quaranta et al. 2024, technical estimate https://doi.org/10.1016/j.est.2024.114431",
    "JRC plant sum": "JRC hydro-power-database https://github.com/energy-modelling-toolkit/hydro-power-database",
    "highest stored": "highest weekly stored energy, ENTSO-E Transparency 16.1.D "
                      "https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show",
}
# Source text of the countries whose capacity is ENTSO-E stored energy divided by a national filling percentage
NATIONAL_SHARE_SOURCE = {
    "IT": "ENTSO-E stored energy divided by the Terna filling percentage, Terna Rapporto Mensile "
          "Dicembre 2025 p. 17 https://download.terna.it/terna/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf",
    "MK": "ENTSO-E stored energy divided by the ESM filling percentage, ESM data reported by Serbia Energy, "
          "6 November 2025 https://serbia-energy.eu/north-macedonia-faces-critically-low-hydropower-reserves-amid-prolonged-drought/",
}


def source_text(row: pd.Series) -> str:
    """Where the recommended value of one country comes from, with a link."""
    basis = row["basis"]
    if basis in ("national operator", "industry association"):
        return f"{row['national_source']} {row['national_url']}"
    if basis.startswith("highest stored"):  # also 'highest stored (above ...)'
        return SOURCE_BY_BASIS["highest stored"]
    if basis == "national share":
        return NATIONAL_SHARE_SOURCE[row.name]  # rows are indexed by country
    return SOURCE_BY_BASIS[basis]


def write_updated_pypsa_eur_file(table: pd.DataFrame):
    """Write results/hydro_capacities.csv in the format of PyPSA-Eur's data/hydro_capacities.csv.

    - E_store[TWh] is the recommended value; countries without one keep the file value.
    - Countries with a recommended value that are missing from the file (AL, ME, MK) are added,
      with '-' (read as missing by PyPSA-Eur) in the other columns.
    - p_nom_discharge[GW], p_nom_store[GW] and InflowHourlyAvg[GWh] are copied unchanged.
    - E_store_source says where each E_store value comes from. PyPSA-Eur reads the file with
      comment="#", so no source text may contain '#'.
    """
    # read as text, so the unchanged columns are written back exactly as they were
    file = pd.read_csv(RAW_DIR / "pypsa-eur_hydro_capacities.csv", index_col=0, dtype=str)
    recommended = table.set_index("country")

    missing_from_file = [c for c in recommended.index
                         if c not in file.index and pd.notna(recommended.at[c, "recommended_TWh"])]
    for country in missing_from_file:
        file.loc[country] = "-"

    for country in file.index:
        row = recommended.loc[country]
        if pd.isna(row["recommended_TWh"]):
            file.at[country, "E_store_source"] = "unchanged: no source has a value for this country"
            continue
        file.at[country, "E_store[TWh]"] = f"{row['recommended_TWh']:g}"  # e.g. 87.438, 3.5, 0.003
        file.at[country, "E_store_source"] = source_text(row)

    assert not file["E_store_source"].str.contains("#").any(), "PyPSA-Eur would cut the line at '#'"

    out_file = RESULTS_DIR / "hydro_capacities.csv"
    with open(out_file, "w") as f:
        f.write(
            "# E_store[TWh]: recommended values (see E_store_source), from "
            "https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.3/storage_capacity\n"
        )
        f.write("# The other columns are unchanged from PyPSA-Eur data/hydro_capacities.csv, commit 109fec0.\n")
        file.to_csv(f)


# ---------------------------------------------------------------------------------------------------
# Building the table
# ---------------------------------------------------------------------------------------------------

def main():
    pypsa_eur_file = load_pypsa_eur_file()
    pecd_reservoir = load_pecd_reservoir()
    quaranta = load_quaranta()
    jrc = load_jrc()
    entsoe_highest_stored = load_entsoe_highest_stored()
    national = pd.read_csv(MANUAL_DIR / "national_storage.csv", index_col="country")
    manual_choices = pd.read_csv(MANUAL_DIR / "storage_choices.csv", index_col="country")

    rows = []
    for country, name in COUNTRY_NAMES.items():
        file_TWh = value_for(pypsa_eur_file, country)
        if file_TWh is None:
            used_TWh = None
        else:
            used_TWh = max(file_TWh, PYPSA_EUR_MINIMUM_TWH)  # what PyPSA-Eur works with, see top of file

        row = {
            "country": country,
            "name": name,
            "pypsa_eur_file_TWh": file_TWh,
            "pypsa_eur_used_TWh": used_TWh,
            "national_TWh": value_for(national["storage_TWh"], country),
            "national_source": national["source"].get(country),
            "national_url": national["url"].get(country),
            "pecd_reservoir_TWh": value_for(pecd_reservoir, country),
            "entsoe_highest_stored_TWh": value_for(entsoe_highest_stored, country),
            "quaranta_entsoe_TWh": value_for(quaranta["entsoe_TWh"], country),
            "quaranta_technical_TWh": value_for(quaranta["technical_TWh"], country),
            "jrc_plants_TWh": value_for(jrc["storage_TWh"], country),
            "jrc_reservoir_GW": value_for(jrc["turbine_GW"], country),
        }

        recommended_TWh, basis = choose_recommended(country, row, national, manual_choices)
        row["recommended_TWh"] = recommended_TWh
        row["basis"] = basis

        # How many times the recommended value the file has (1 = the same)
        if file_TWh is not None and recommended_TWh:
            row["file_over_recommended"] = file_TWh / recommended_TWh
        else:
            row["file_over_recommended"] = None

        rows.append(row)

    table = pd.DataFrame(rows)
    numeric_columns = table.select_dtypes("number").columns
    table[numeric_columns] = table[numeric_columns].round(3)

    RESULTS_DIR.mkdir(exist_ok=True)
    table.to_csv(RESULTS_DIR / "storage_table.csv", index=False)
    write_updated_pypsa_eur_file(table)
    print(table[["country", "pypsa_eur_file_TWh", "recommended_TWh", "basis"]].to_string(index=False))


if __name__ == "__main__":
    main()
