# SPDX-FileCopyrightText: Contributors to hydro_overview_for_PyPSA-Eur
#
# SPDX-License-Identifier: MIT
"""
Recompute the storage capacities that are derived rather than published.

ES: REE publishes the monthly stored energy and filling share, so capacity =
stored ÷ share (month ``SPAIN_MONTH``; the range over all months is printed).
IT and MK: Terna and ESM publish only a filling percentage, so capacity = ENTSO-E
stored energy in the last week ending on or before that date ÷ percentage.

Prints each step and compares with ``data/manual/``; ``--write`` updates it.
"""

import argparse
import json
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
MANUAL_DIR = ROOT / "data" / "manual"

REE_URL = (
    "https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas"
    "?start_date={year}-01-01T00:00&end_date={year}-12-31T23:59&time_trunc=month"
)
SPAIN_FIRST_MONTH = "2014-12"
SPAIN_MONTH = "2026-10"  # latest month when the analysis was made

# filling percentage on a date, and where it is published
FILLING_PERCENT = {
    "IT": {"2025-12-31": 34.1, "2024-12-31": 46.0},
    "MK": {"2025-11-06": 21.0},  # ESM: 124 GWh stored, matching ENTSO-E that week
}
FILLING_SOURCE = {
    "IT": "Terna, Rapporto Mensile Dicembre 2025, p. 17: https://download.terna.it/terna/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf",
    "MK": "ESM via Serbia Energy, 6 November 2025: https://serbia-energy.eu/north-macedonia-faces-critically-low-hydropower-reserves-amid-prolonged-drought/",
}


def download_ree_reserves() -> pd.DataFrame:
    """Monthly stored energy (TWh) and filling share of 'Total reservas'."""
    rows = []
    for year in range(int(SPAIN_FIRST_MONTH[:4]), pd.Timestamp.now().year + 1):
        request = urllib.request.Request(
            REE_URL.format(year=year), headers={"User-Agent": "hydro-overview"}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            series = json.load(response)["included"]
        total = next(s for s in series if s["attributes"]["title"].startswith("Total"))
        rows += total["attributes"]["values"]

    reserves = pd.DataFrame(rows)
    return pd.DataFrame(
        {
            "month": reserves["datetime"].str[:7],
            "stored_TWh": reserves["value"] / 1e6,  # MWh, although titled GWh
            "filling_share": reserves["percentage"],
        }
    )


def spain() -> float:
    reserves = download_ree_reserves().query("month >= @SPAIN_FIRST_MONTH")
    capacity = reserves["stored_TWh"] / reserves["filling_share"]
    chosen = reserves.index[reserves["month"] == SPAIN_MONTH][0]

    print("ES (REE, 'Total reservas')")
    print(
        f"  {SPAIN_MONTH}: {reserves.at[chosen, 'stored_TWh']:.4f} TWh"
        f" / {reserves.at[chosen, 'filling_share']:.4f} = {capacity[chosen]:.4f} TWh"
    )
    print(
        f"  all {len(capacity)} months since {SPAIN_FIRST_MONTH}: "
        f"{capacity.min():.3f} to {capacity.max():.3f} TWh "
        f"(median {capacity.median():.3f})"
    )
    return float(capacity[chosen])


def from_filling_percent(country: str) -> float:
    weekly = pd.read_csv(
        RAW_DIR / "entsoe_stored_energy_weekly.csv", parse_dates=["date"]
    )
    stored = weekly.query("country == @country").set_index("date")["stored_TWh"]

    print(f"{country} ({FILLING_SOURCE[country]})")
    capacities = []
    for date, percent in FILLING_PERCENT[country].items():
        week_end = stored.index[stored.index <= date].max()
        capacities.append(stored[week_end] / (percent / 100))
        print(
            f"  {date}: week ending {week_end.date()} {stored[week_end]:.4f} TWh"
            f" / {percent} % = {capacities[-1]:.4f} TWh"
        )
    mean = sum(capacities) / len(capacities)
    print(f"  mean: {mean:.4f} TWh")
    return mean


def compare_and_write(file_name: str, country: str, value: float, write: bool):
    path = MANUAL_DIR / file_name
    table = pd.read_csv(path, index_col="country")
    current = table.at[country, "storage_TWh"]
    print(f"  in {file_name}: {current} TWh (difference {value - current:+.4f})")
    if write:
        table.at[country, "storage_TWh"] = round(value, 4)
        table.to_csv(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update data/manual")
    args = parser.parse_args()

    compare_and_write("national_storage.csv", "ES", spain(), args.write)
    for country in FILLING_PERCENT:
        compare_and_write(
            "storage_choices.csv", country, from_filling_percent(country), args.write
        )
