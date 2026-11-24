"""Recompute the two national storage figures that are derived instead of published directly: Spain and Italy.

Run:
    python scripts/national_calculations.py           # print both calculations and compare with data/manual
    python scripts/national_calculations.py --write   # also write the results into data/manual

Spain (REE):
    REE publishes the stored energy of the Spanish hydro reserves and how full they are (a share), every month,
    but not the capacity. Capacity = stored energy / filling share. We use the month SPAIN_MONTH.
    The data is downloaded from the REE API (no token needed). The script also prints the range over all
    months since December 2014, which shows how little the choice of month matters.

Italy (Terna + ENTSO-E):
    Terna publishes only how full Italy's reservoirs are (a percentage of the maximum), not the capacity.
    The percentages below are typed in from Terna's monthly report (they are in a PDF). The stored energy on
    the same date comes from the ENTSO-E series in data/raw/entsoe_stored_energy_weekly.csv: the last week
    that ends on or before 31 December. Capacity = stored energy / percentage, averaged over the two years.

Output with --write:
    data/manual/national_storage.csv   storage_TWh of ES
    data/manual/storage_choices.csv    storage_TWh of IT
"""
import argparse
import json
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
MANUAL_DIR = ROOT / "data" / "manual"

# ---------------------------------------------------------------------------------------------------
# Spain
# ---------------------------------------------------------------------------------------------------

REE_URL = ("https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas"
           "?start_date={year}-01-01T00:00&end_date={year}-12-31T23:59&time_trunc=month")
SPAIN_FIRST_MONTH = "2014-12"
SPAIN_MONTH = "2026-10"  # the latest month when the analysis was made


def download_ree_reserves() -> pd.DataFrame:
    """Monthly stored energy (TWh) and filling share of the Spanish hydro reserves ('Total reservas')."""
    first_year, last_year = int(SPAIN_FIRST_MONTH[:4]), pd.Timestamp.now().year
    rows = []
    for year in range(first_year, last_year + 1):
        request = urllib.request.Request(REE_URL.format(year=year), headers={"User-Agent": "hydro-storage-pypsa-eur"})
        with urllib.request.urlopen(request, timeout=60) as response:
            series = json.load(response)["included"]
        total = next(s for s in series if s["attributes"]["title"].startswith("Total"))
        rows += total["attributes"]["values"]

    reserves = pd.DataFrame(rows)
    return pd.DataFrame({
        "month": reserves["datetime"].str[:7],
        "stored_TWh": reserves["value"] / 1e6,  # the API reports MWh, although its title says GWh
        "filling_share": reserves["percentage"],
    })


def spain() -> float:
    reserves = download_ree_reserves()
    reserves = reserves[reserves["month"] >= SPAIN_FIRST_MONTH].copy()
    reserves["capacity_TWh"] = reserves["stored_TWh"] / reserves["filling_share"]

    chosen = reserves[reserves["month"] == SPAIN_MONTH].iloc[0]
    print("Spain (REE, 'Total reservas')")
    print(f"  {SPAIN_MONTH}: stored {chosen['stored_TWh']:.4f} TWh / filling share {chosen['filling_share']:.4f}"
          f" = {chosen['capacity_TWh']:.4f} TWh")
    print(f"  all {len(reserves)} months since {SPAIN_FIRST_MONTH}: {reserves['capacity_TWh'].min():.3f} to "
          f"{reserves['capacity_TWh'].max():.3f} TWh (median {reserves['capacity_TWh'].median():.3f})")
    return float(chosen["capacity_TWh"])


# ---------------------------------------------------------------------------------------------------
# Italy
# ---------------------------------------------------------------------------------------------------

TERNA_REPORT = ("Terna, Rapporto Mensile sul Sistema Elettrico, Dicembre 2025, p. 17: "
                "https://www.rinnovabili.it/wp-content/uploads/2026/01/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf")
# Filling percentage of Italy's reservoirs ("rapporto tra l'invaso e l'invaso massimo") at the end of the month
TERNA_FILLING_PERCENT = {
    "2025-12-31": 34.1,
    "2024-12-31": 46.0,
}


def italy() -> float:
    weekly = pd.read_csv(RAW_DIR / "entsoe_stored_energy_weekly.csv", parse_dates=["date"])
    stored = weekly[weekly["country"] == "IT"].set_index("date")["stored_TWh"].sort_index()

    print("Italy (Terna filling percentage, ENTSO-E stored energy)")
    print(f"  {TERNA_REPORT}")
    capacities = []
    for date, percent in TERNA_FILLING_PERCENT.items():
        # the last ENTSO-E week that ends on or before the Terna date
        week_end = stored.index[stored.index <= pd.Timestamp(date)].max()
        capacity = stored[week_end] / (percent / 100)
        capacities.append(capacity)
        print(f"  {date}: ENTSO-E week ending {week_end.date()} stored {stored[week_end]:.4f} TWh"
              f" / {percent} % = {capacity:.4f} TWh")

    mean = sum(capacities) / len(capacities)
    print(f"  mean: {mean:.4f} TWh")
    return mean


# ---------------------------------------------------------------------------------------------------

def compare_and_write(file_name: str, country: str, value_TWh: float, write: bool):
    path = MANUAL_DIR / file_name
    table = pd.read_csv(path, index_col="country")
    current = table.at[country, "storage_TWh"]
    print(f"  in data/manual/{file_name}: {current} TWh (difference {value_TWh - current:+.4f})")
    if write:
        table.at[country, "storage_TWh"] = round(value_TWh, 4)
        table.to_csv(path)
        print(f"  written: {round(value_TWh, 4)} TWh")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="write the results into data/manual")
    args = parser.parse_args()

    compare_and_write("national_storage.csv", "ES", spain(), args.write)
    print()
    compare_and_write("storage_choices.csv", "IT", italy(), args.write)


if __name__ == "__main__":
    main()
