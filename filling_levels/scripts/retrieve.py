"""Download the raw inputs for the filling levels into data/raw/ (no token needed).

Run:
    python scripts/retrieve.py                        # all files below
    python scripts/retrieve.py --out-dir some/folder  # write somewhere else, e.g. to compare with the shipped copies
    python scripts/retrieve.py --refresh              # also download the PyPSA-Eur and PECD files again

Files written:
    nve_filling_weekly.csv               NVE reservoir statistics, Norway, weekly
    bfe_filling_weekly.csv               BFE reservoir content, Switzerland, weekly
    ree_reserves_monthly.csv             REE hydroelectric reserves, Spain, monthly
    rte_water_reserves_weekly.csv        RTE water reserves, France, weekly (only to check the Energy-Charts series)
    energy_charts_stored_energy.csv      Energy-Charts (Fraunhofer ISE) stored energy from ENTSO-E,
                                         weekly or daily, every country it publishes
    pypsa-eur_hydro_capacities.csv       PyPSA-Eur data/hydro_capacities.csv, pinned commit (coverage only)
    pecd_storage_GWh.csv                 ENTSO-E PECD (Zenodo 3985078), storage summed per country and type

The filling level series are always downloaded again. The PyPSA-Eur and PECD files are not downloaded
again if they already exist (use --refresh). scripts/build_filling_levels.py turns them into filling levels.

Not downloaded here: entsoe_stored_energy_weekly.csv (ENTSO-E Transparency 16.1.D, needs a token). It is
a copy of ../storage_capacity/data/raw/entsoe_stored_energy_weekly.csv and is only used to compare the
Swiss series with a second source (results/sources.csv).
"""
import argparse
import io
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = ROOT / "data" / "raw"

# PyPSA-Eur data/hydro_capacities.csv, from a pinned commit so the content cannot change
PYPSA_EUR_FILE = "pypsa-eur_hydro_capacities.csv"
PYPSA_EUR_URL = (
    "https://raw.githubusercontent.com/PyPSA/pypsa-eur/"
    "109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv"
)

# ENTSO-E Pan-European Climate Database (PECD) hydro capacities on Zenodo
PECD_URL = "https://zenodo.org/records/3985078/files/PECD-hydro-capacities.csv?download=1"
PECD_FILE = "pecd_storage_GWh.csv"
# PECD plant type -> short name in our file
PECD_TYPES = {
    "Run-of-River and pondage": "ror_pondage",
    "Reservoir": "reservoir",
    "Pump Storage - Open Loop": "mixed",
    "Pump Storage - Closed Loop": "pure",
}

# Countries asked from Energy-Charts
COUNTRIES = ["AL", "AT", "BA", "BE", "BG", "CH", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU",
             "IE", "IT", "LT", "LU", "LV", "ME", "MK", "NL", "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "XK"]
PAUSE_BETWEEN_REQUESTS_S = 0.3   # be gentle with the servers


# ---------------------------------------------------------------------------------------------------
# Plain downloads
# ---------------------------------------------------------------------------------------------------

def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hydro-storage-pypsa-eur"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def retrieve_pypsa_eur_file(out_dir: Path, refresh: bool):
    out_file = out_dir / PYPSA_EUR_FILE
    if out_file.exists() and not refresh:
        print("already there:", PYPSA_EUR_FILE)
        return
    out_file.write_bytes(download(PYPSA_EUR_URL))
    print("downloaded", PYPSA_EUR_FILE)


def retrieve_pecd(out_dir: Path, refresh: bool):
    """Storage (GWh) per country and plant type from the PECD hydro capacities."""
    out_file = out_dir / PECD_FILE
    if out_file.exists() and not refresh:
        print("already there:", PECD_FILE)
        return

    pecd = pd.read_csv(io.BytesIO(download(PECD_URL)), encoding="utf-8-sig")

    # keep the storage rows (unit GWh) of the four plant types; leave out the pumping figures
    variable = pecd["variable"].astype(str)
    is_storage = variable.str.contains("(GWh)", regex=False) & ~variable.str.contains("pumping")
    pecd = pecd[pecd["type"].isin(PECD_TYPES) & is_storage]

    storage = pd.DataFrame({
        "country": pecd["zone"].str[:2].replace({"UK": "GB"}),  # zones such as NOS1 or ITCN -> country
        "type": pecd["type"].map(PECD_TYPES),
        "storage_GWh": pecd["value"].abs(),
    })
    storage = storage.groupby(["country", "type"], as_index=False)["storage_GWh"].sum()

    storage.to_csv(out_file, index=False, float_format="%.3f")
    print("downloaded ENTSO-E PECD:", len(storage), "rows")


# ---------------------------------------------------------------------------------------------------
# Filling level series
# ---------------------------------------------------------------------------------------------------

NVE_URL = "https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData"
BFE_URL = "https://www.uvek-gis.admin.ch/BFE/ogd/17/ogd17_fuellungsgrad_speicherseen.csv"
REE_URL = (
    "https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas"
    "?start_date={year}-01-01T00:00&end_date={year}-12-31T23:59&time_trunc=month"
)
RTE_URL = "https://analysesetdonnees.rte-france.com/system/files/graphDownloads/RTE_PAD_water_reserves.csv"
ENERGY_CHARTS_URL = "https://energy-charts.info/charts/filling_level/data/{code}/year_storage.json"
# REE values are dated at the end of the month, so December 2009 gives the level on 1 January 2010
REE_FIRST_YEAR = 2009
FILLING_FILES = {
    "NO": "nve_filling_weekly.csv",
    "CH": "bfe_filling_weekly.csv",
    "ES": "ree_reserves_monthly.csv",
    "FR": "rte_water_reserves_weekly.csv",
    "energy_charts": "energy_charts_stored_energy.csv",
}


def retrieve_nve(out_dir: Path):
    """Norway: filling level, stored energy and capacity (TWh), weekly."""
    df = pd.DataFrame(json.loads(download(NVE_URL))).query("omrType == 'NO'")
    df = pd.DataFrame({
        "date": pd.to_datetime(df["dato_Id"]).dt.date,
        "fill": df["fyllingsgrad"],
        "stored_TWh": df["fylling_TWh"],
        "capacity_TWh": df["kapasitet_TWh"],
    }).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["NO"], index=False)
    print("downloaded NVE:", len(df), "weeks")


def retrieve_bfe(out_dir: Path):
    """Switzerland: stored energy and capacity (TWh), weekly."""
    df = pd.read_csv(io.BytesIO(download(BFE_URL)), parse_dates=["Datum"])
    df = pd.DataFrame({
        "date": df["Datum"].dt.date,
        "stored_TWh": df["TotalCH_speicherinhalt_gwh"] / 1e3,
        "capacity_TWh": df["TotalCH_max_speicherinhalt_gwh"] / 1e3,
    }).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["CH"], index=False)
    print("downloaded BFE:", len(df), "weeks")


def retrieve_ree(out_dir: Path):
    """Spain: stored energy (TWh) and filling level of all reservoirs ("Total"), monthly, dated at the month end."""
    rows = []
    for year in range(REE_FIRST_YEAR, pd.Timestamp.today().year + 1):
        included = json.loads(download(REE_URL.format(year=year)))["included"]
        total = next(i for i in included if i["attributes"]["title"].startswith("Total"))
        rows += total["attributes"]["values"]
        time.sleep(PAUSE_BETWEEN_REQUESTS_S)
    df = pd.DataFrame(rows)
    # local date of the first day of the month (the time zone offset changes with summer time)
    date = pd.to_datetime(df["datetime"].str[:10]) + pd.offsets.MonthEnd(0)
    df = pd.DataFrame({
        "date": date.dt.date,
        "stored_TWh": df["value"] / 1e6,  # the API reports MWh
        "fill": df["percentage"],
    }).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["ES"], index=False)
    print("downloaded REE:", len(df), "months")


def retrieve_rte(out_dir: Path):
    """France: stored energy (TWh), weekly, dated at the end of the ISO week (Sunday)."""
    df = pd.read_csv(io.BytesIO(download(RTE_URL)), sep=";", encoding="utf-8-sig", decimal=",")
    year, week = zip(*(d.split("-") for d in df["Date"]))
    labels = [f"{y}-W{int(w):02d}-7" for y, w in zip(year, week)]
    df = pd.DataFrame({
        "date": pd.to_datetime(labels, format="%G-W%V-%u").date,
        "stored_TWh": df["Valeur (GWh)"].astype(float).values / 1e3,
    }).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["FR"], index=False)
    print("downloaded RTE:", len(df), "weeks")


def energy_charts_stored(code: str) -> pd.Series | None:
    """Stored energy in TWh (weekly values dated at the end of the week), or None if not published."""
    try:
        series = json.loads(download(ENERGY_CHARTS_URL.format(code=code.lower())))[0]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    index = pd.to_datetime(series["xAxisValues"], unit="ms", utc=True).tz_localize(None)
    stored = pd.Series(series["data"], index=index, dtype=float).dropna().sort_index()
    if stored.index.to_series().diff().median() == pd.Timedelta(days=7):
        stored.index = stored.index + pd.Timedelta(days=6)
    return stored[~stored.index.duplicated()]


def retrieve_energy_charts(out_dir: Path):
    """Stored energy (TWh) of every country that Energy-Charts publishes; countries without a series are left out."""
    frames = []
    for code in COUNTRIES:
        stored = energy_charts_stored(code)
        time.sleep(PAUSE_BETWEEN_REQUESTS_S)
        if stored is None:
            print(code, "- not published")
            continue
        print(code, f"{len(stored)} values, peak {stored.max():.3f} TWh")
        frames.append(pd.DataFrame({"country": code, "date": stored.index.date, "stored_TWh": stored.values}))
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(out_dir / FILLING_FILES["energy_charts"], index=False)
    print("downloaded Energy-Charts:", df["country"].nunique(), "countries")


def retrieve_filling_levels(out_dir: Path):
    retrieve_nve(out_dir)
    retrieve_bfe(out_dir)
    retrieve_ree(out_dir)
    retrieve_rte(out_dir)
    retrieve_energy_charts(out_dir)


# ---------------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR,
                        help=f"folder to write to (default: {DEFAULT_OUT_DIR.relative_to(ROOT)})")
    parser.add_argument("--refresh", action="store_true",
                        help="download the PyPSA-Eur and PECD files again even if they are already there")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    retrieve_filling_levels(args.out_dir)
    retrieve_pypsa_eur_file(args.out_dir, args.refresh)
    retrieve_pecd(args.out_dir, args.refresh)


if __name__ == "__main__":
    main()
