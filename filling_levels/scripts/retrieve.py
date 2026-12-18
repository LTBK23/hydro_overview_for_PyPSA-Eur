# SPDX-FileCopyrightText: Contributors to hydro_overview_for_PyPSA-Eur
#
# SPDX-License-Identifier: MIT
"""
Download the raw inputs of the filling levels into ``data/raw/`` (no token).

Filling level series of NVE (NO), BFE (CH), RTE (FR, only as a check) and
Energy-Charts (stored energy from ENTSO-E, every country it publishes), and,
for comparison, PyPSA-Eur ``data/hydro_capacities.csv`` (pinned commit) and
ENTSO-E PECD storage per country and type. ``entsoe_stored_energy_weekly.csv``
is a copy from ``../storage_capacity/data/raw/`` and not downloaded here.
"""

import argparse
import io
import json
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
PECD_URL = (
    "https://zenodo.org/records/3985078/files/PECD-hydro-capacities.csv?download=1"
)
PECD_FILE = "pecd_storage_GWh.csv"
# PECD plant type -> short name in our file
PECD_TYPES = {
    "Run-of-River and pondage": "ror_pondage",
    "Reservoir": "reservoir",
    "Pump Storage - Open Loop": "mixed",
    "Pump Storage - Closed Loop": "pure",
}

COUNTRIES = [
    "AL",
    "AT",
    "BA",
    "BE",
    "BG",
    "CH",
    "CZ",
    "DE",
    "DK",
    "EE",
    "ES",
    "FI",
    "FR",
    "GB",
    "GR",
    "HR",
    "HU",
    "IE",
    "IT",
    "LT",
    "LU",
    "LV",
    "ME",
    "MK",
    "NL",
    "NO",
    "PL",
    "PT",
    "RO",
    "RS",
    "SE",
    "SI",
    "SK",
    "XK",
]


def download(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "hydro-storage-pypsa-eur"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def retrieve_pypsa_eur_file(out_dir: Path):
    (out_dir / PYPSA_EUR_FILE).write_bytes(download(PYPSA_EUR_URL))


def retrieve_pecd(out_dir: Path):
    """Storage (GWh) per country and plant type, without the pumping figures."""
    pecd = pd.read_csv(io.BytesIO(download(PECD_URL)), encoding="utf-8-sig")

    variable = pecd["variable"].astype(str)
    is_storage = variable.str.contains("(GWh)", regex=False) & ~variable.str.contains(
        "pumping"
    )
    pecd = pecd[pecd["type"].isin(PECD_TYPES) & is_storage]

    storage = pd.DataFrame(
        {
            "country": pecd["zone"]
            .str[:2]
            .replace({"UK": "GB"}),  # zones such as NOS1 or ITCN -> country
            "type": pecd["type"].map(PECD_TYPES),
            "storage_GWh": pecd["value"].abs(),
        }
    )
    storage = storage.groupby(["country", "type"], as_index=False)["storage_GWh"].sum()

    storage.to_csv(out_dir / PECD_FILE, index=False, float_format="%.3f")


NVE_URL = (
    "https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData"
)
BFE_URL = (
    "https://www.uvek-gis.admin.ch/BFE/ogd/17/ogd17_fuellungsgrad_speicherseen.csv"
)
RTE_URL = "https://analysesetdonnees.rte-france.com/system/files/graphDownloads/RTE_PAD_water_reserves.csv"
ENERGY_CHARTS_URL = (
    "https://energy-charts.info/charts/filling_level/data/{code}/year_storage.json"
)
FILLING_FILES = {
    "NO": "nve_filling_weekly.csv",
    "CH": "bfe_filling_weekly.csv",
    "FR": "rte_water_reserves_weekly.csv",
    "energy_charts": "energy_charts_stored_energy.csv",
}


def retrieve_nve(out_dir: Path):
    """Norway: filling level, stored energy and capacity (TWh), weekly."""
    df = pd.DataFrame(json.loads(download(NVE_URL))).query("omrType == 'NO'")
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(df["dato_Id"]).dt.date,
            "fill": df["fyllingsgrad"],
            "stored_TWh": df["fylling_TWh"],
            "capacity_TWh": df["kapasitet_TWh"],
        }
    ).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["NO"], index=False)
    print("downloaded NVE:", len(df), "weeks")


def retrieve_bfe(out_dir: Path):
    """Switzerland: stored energy and capacity (TWh), weekly."""
    df = pd.read_csv(io.BytesIO(download(BFE_URL)), parse_dates=["Datum"])
    df = pd.DataFrame(
        {
            "date": df["Datum"].dt.date,
            "stored_TWh": df["TotalCH_speicherinhalt_gwh"] / 1e3,
            "capacity_TWh": df["TotalCH_max_speicherinhalt_gwh"] / 1e3,
        }
    ).sort_values("date")
    df.to_csv(out_dir / FILLING_FILES["CH"], index=False)
    print("downloaded BFE:", len(df), "weeks")


def retrieve_rte(out_dir: Path):
    """France: stored energy (TWh), weekly, dated at the end of the ISO week (Sunday)."""
    df = pd.read_csv(
        io.BytesIO(download(RTE_URL)), sep=";", encoding="utf-8-sig", decimal=","
    )
    year, week = zip(*(d.split("-") for d in df["Date"]))
    labels = [f"{y}-W{int(w):02d}-7" for y, w in zip(year, week)]
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(labels, format="%G-W%V-%u").date,
            "stored_TWh": df["Valeur (GWh)"].astype(float).values / 1e3,
        }
    ).sort_values("date")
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
    """Stored energy (TWh) of every country that Energy-Charts publishes."""
    frames = []
    for code in COUNTRIES:
        stored = energy_charts_stored(code)
        if stored is None:
            print(code, "- not published")
            continue
        print(code, f"{len(stored)} values, peak {stored.max():.3f} TWh")
        frames.append(
            pd.DataFrame(
                {
                    "country": code,
                    "date": stored.index.date,
                    "stored_TWh": stored.values,
                }
            )
        )
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(out_dir / FILLING_FILES["energy_charts"], index=False)
    print("downloaded Energy-Charts:", df["country"].nunique(), "countries")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    out_dir = parser.parse_args().out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    retrieve_nve(out_dir)
    retrieve_bfe(out_dir)
    retrieve_rte(out_dir)
    retrieve_energy_charts(out_dir)
    retrieve_pypsa_eur_file(out_dir)
    retrieve_pecd(out_dir)


if __name__ == "__main__":
    main()
