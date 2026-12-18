# SPDX-FileCopyrightText: Contributors to hydro_overview_for_PyPSA-Eur
#
# SPDX-License-Identifier: MIT
"""
Build the reservoir storage table per country and the updated PyPSA-Eur file.

Writes ``results/storage_table.csv`` with every source next to the recommended
value, and ``results/hydro_capacities.csv``, PyPSA-Eur's
``data/hydro_capacities.csv`` with ``E_store[TWh]`` replaced by the recommended
value and a new column ``E_store_source``. The rules for the recommended value
are in ``choose_recommended`` and in the README.
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
MANUAL_DIR = ROOT / "data" / "manual"
RESULTS_DIR = ROOT / "results"

COUNTRY_NAMES = {
    "AL": "Albania",
    "AT": "Austria",
    "BA": "Bosnia and Herzegovina",
    "BE": "Belgium",
    "BG": "Bulgaria",
    "CH": "Switzerland",
    "CZ": "Czechia",
    "DE": "Germany",
    "DK": "Denmark",
    "EE": "Estonia",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "United Kingdom",
    "GR": "Greece",
    "HR": "Croatia",
    "HU": "Hungary",
    "IE": "Ireland",
    "IT": "Italy",
    "LT": "Lithuania",
    "LU": "Luxembourg",
    "LV": "Latvia",
    "ME": "Montenegro",
    "MK": "North Macedonia",
    "NL": "Netherlands",
    "NO": "Norway",
    "PL": "Poland",
    "PT": "Portugal",
    "RO": "Romania",
    "RS": "Serbia",
    "SE": "Sweden",
    "SI": "Slovenia",
    "SK": "Slovakia",
    "XK": "Kosovo",
}

MIN_SOURCE_TWH = 0.05  # PECD and Quaranta's ENTSO-E figure are used from this size
ROUNDING_TOLERANCE_TWH = 0.005  # ENTSO-E's highest week only wins above this
PYPSA_EUR_MINIMUM_TWH = 0.2  # clip(lower=0.2) in add_electricity.py

ENTSOE_STORED_URL = "https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show"
QUARANTA_URL = "https://doi.org/10.1016/j.est.2024.114431"
SOURCE_BY_BASIS = {
    "ENTSO-E PECD": "ENTSO-E PECD hydro capacities, reservoir https://zenodo.org/records/3985078",
    "ENTSO-E via Quaranta et al.": f"ENTSO-E figure quoted by Quaranta et al. 2024 {QUARANTA_URL}",
    "Quaranta et al. technical": f"Quaranta et al. 2024, technical estimate {QUARANTA_URL}",
    "JRC plant sum": "JRC hydro-power-database https://github.com/energy-modelling-toolkit/hydro-power-database",
    "highest stored": f"highest weekly stored energy, ENTSO-E Transparency 16.1.D {ENTSOE_STORED_URL}",
}
NATIONAL_SHARE_SOURCE = {
    "IT": "ENTSO-E stored energy divided by the Terna filling percentage, Terna Rapporto Mensile Dicembre 2025 p. 17 https://download.terna.it/terna/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf",
    "MK": "ENTSO-E stored energy divided by the ESM filling percentage, ESM data reported by Serbia Energy, 6 November 2025 https://serbia-energy.eu/north-macedonia-faces-critically-low-hydropower-reserves-amid-prolonged-drought/",
}


def read_sources() -> pd.DataFrame:
    """All sources in TWh per country (the columns of ``storage_table.csv``)."""
    file = pd.read_csv(RAW_DIR / "pypsa-eur_hydro_capacities.csv", index_col=0)
    national = pd.read_csv(MANUAL_DIR / "national_storage.csv", index_col="country")
    pecd = pd.read_csv(RAW_DIR / "pecd_storage_GWh.csv").query("type == 'reservoir'")
    quaranta = pd.read_csv(MANUAL_DIR / "quaranta2024_storage.csv", index_col="country")
    weekly = pd.read_csv(RAW_DIR / "entsoe_stored_energy_weekly.csv")
    corrections = pd.read_csv(MANUAL_DIR / "entsoe_peak_overrides.csv", index_col=0)

    # JRC: reservoir plants only; pumped-storage plants (HPHS) are left out, since
    # the pump capacity is missing for many, so mixed and pure cannot be told apart
    jrc = pd.read_csv(RAW_DIR / "jrc-hydro-power-plant-database.csv")
    jrc = jrc.query("type == 'HDAM'").assign(
        country=jrc["country_code"].replace({"EL": "GR", "UK": "GB"})
    )
    jrc = jrc.groupby("country")[
        ["storage_capacity_MWh", "installed_capacity_MW"]
    ].sum()

    highest = weekly.groupby("country")["stored_TWh"].max()
    sources = pd.DataFrame(
        {
            "name": COUNTRY_NAMES,
            "pypsa_eur_file_TWh": file["E_store[TWh]"],
            "national_TWh": national["storage_TWh"],
            "national_source": national["source"],
            "national_url": national["url"],
            "pecd_reservoir_TWh": pecd.set_index("country")["storage_GWh"] / 1e3,
            "entsoe_highest_stored_TWh": corrections["peak_TWh"].combine_first(highest),
            "quaranta_entsoe_TWh": quaranta["entsoe_reported_GWh"] / 1e3,
            "quaranta_technical_TWh": quaranta["reservoir_technical_GWh"] / 1e3,
            "jrc_plants_TWh": jrc["storage_capacity_MWh"] / 1e6,
            "jrc_reservoir_GW": jrc["installed_capacity_MW"] / 1e3,
        }
    ).reindex(list(COUNTRY_NAMES))
    sources.insert(
        2,
        "pypsa_eur_used_TWh",
        sources["pypsa_eur_file_TWh"].clip(lower=PYPSA_EUR_MINIMUM_TWH),
    )
    sources["national_basis"] = national["kind"].replace(
        "national", "national operator"
    )
    return sources.rename_axis("country")


def choose_recommended(row: pd.Series, choices: pd.DataFrame) -> tuple[float, str]:
    """Recommended storage (TWh) and its basis; the first rule with a value wins."""
    if pd.notna(row["national_TWh"]):
        value, basis = row["national_TWh"], row["national_basis"]
    elif row.name in choices.index:  # documented manual choice, final
        return choices.at[row.name, "storage_TWh"], choices.at[row.name, "basis"]
    elif row["pecd_reservoir_TWh"] >= MIN_SOURCE_TWH:
        value, basis = row["pecd_reservoir_TWh"], "ENTSO-E PECD"
    elif row["quaranta_entsoe_TWh"] >= MIN_SOURCE_TWH:
        value, basis = row["quaranta_entsoe_TWh"], "ENTSO-E via Quaranta et al."
    elif row["quaranta_technical_TWh"] > 0:
        value, basis = row["quaranta_technical_TWh"], "Quaranta et al. technical"
    elif row["jrc_plants_TWh"] > 0:
        value, basis = row["jrc_plants_TWh"], "JRC plant sum"
    else:
        return float("nan"), "no reference"

    # a reservoir cannot hold more than its capacity
    highest = row["entsoe_highest_stored_TWh"]
    if highest > value + ROUNDING_TOLERANCE_TWH:
        return highest, f"highest stored (above {basis})"
    return value, basis


def source_text(row: pd.Series) -> str:
    """Where the recommended value comes from, with a link."""
    if row["basis"] in ("national operator", "industry association"):
        return f"{row['national_source']} {row['national_url']}"
    if row["basis"] == "national share":
        return NATIONAL_SHARE_SOURCE[row.name]
    return SOURCE_BY_BASIS[row["basis"].split(" (above")[0]]


def write_pypsa_eur_file(table: pd.DataFrame):
    """
    PyPSA-Eur's file with the recommended ``E_store[TWh]`` and its source.

    Countries missing from the file (AL, ME, MK) get '-' in the other columns,
    which PyPSA-Eur reads as missing. The file is read as text, so the other
    columns are written back unchanged.
    """
    file = pd.read_csv(
        RAW_DIR / "pypsa-eur_hydro_capacities.csv", index_col=0, dtype=str
    )
    table = table.dropna(subset="recommended_TWh")
    for country in table.index.difference(file.index):
        file.loc[country] = "-"

    file["E_store_source"] = "unchanged: no source has a value for this country"
    file.loc[table.index, "E_store[TWh]"] = table["recommended_TWh"].map("{:g}".format)
    file.loc[table.index, "E_store_source"] = table.apply(source_text, axis=1)
    # PyPSA-Eur reads the file with comment="#"
    assert not file["E_store_source"].str.contains("#").any()

    with open(RESULTS_DIR / "hydro_capacities.csv", "w") as f:
        f.write(
            "# E_store[TWh]: recommended values (see E_store_source), from "
            "https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.4/storage_capacity\n"
            "# The other columns are unchanged from PyPSA-Eur data/hydro_capacities.csv, commit 109fec0.\n"
        )
        file.to_csv(f)


if __name__ == "__main__":
    table = read_sources()
    choices = pd.read_csv(MANUAL_DIR / "storage_choices.csv", index_col="country")
    table[["recommended_TWh", "basis"]] = table.apply(
        choose_recommended, axis=1, result_type="expand", choices=choices
    )
    # how many times the recommended value the file has
    table["file_over_recommended"] = (
        table["pypsa_eur_file_TWh"] / table["recommended_TWh"]
    )
    table = table.drop(columns="national_basis").round(3)

    RESULTS_DIR.mkdir(exist_ok=True)
    table.to_csv(RESULTS_DIR / "storage_table.csv")
    write_pypsa_eur_file(table)
    print(table[["pypsa_eur_file_TWh", "recommended_TWh", "basis"]].to_string())
