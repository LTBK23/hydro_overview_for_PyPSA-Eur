# SPDX-FileCopyrightText: Contributors to hydro_overview_for_PyPSA-Eur
#
# SPDX-License-Identifier: MIT
"""
Download the raw inputs of the storage table into ``data/raw/``.

JRC hydro-power-database and PyPSA-Eur ``data/hydro_capacities.csv`` (pinned
commits), and ENTSO-E PECD storage per country and plant type. With
``--entsoe``, also the weekly stored energy from the ENTSO-E Transparency
Platform (16.1.D), which needs a token in the environment variable
``ENTSOE_API_KEY``.
"""

import argparse
import io
import os
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = ROOT / "data" / "raw"

GITHUB_FILES = {
    "jrc-hydro-power-plant-database.csv": "https://raw.githubusercontent.com/energy-modelling-toolkit/hydro-power-database/3e8a8378289679073208b39825a99de5ab8b05f5/data/jrc-hydro-power-plant-database.csv",
    "pypsa-eur_hydro_capacities.csv": "https://raw.githubusercontent.com/PyPSA/pypsa-eur/109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv",
}

PECD_URL = (
    "https://zenodo.org/records/3985078/files/PECD-hydro-capacities.csv?download=1"
)
PECD_TYPES = {
    "Run-of-River and pondage": "ror_pondage",
    "Reservoir": "reservoir",
    "Pump Storage - Open Loop": "mixed",
    "Pump Storage - Closed Loop": "pure",
}

COUNTRIES = ["AL", "AT", "BA", "BE", "BG", "CH", "CZ", "DE", "DK", "EE", "ES", "FI"]
COUNTRIES += ["FR", "GB", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "ME", "MK"]
COUNTRIES += ["NL", "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "XK"]
# bidding zones of countries without a country-wide ENTSO-E series
BIDDING_ZONES = {
    "DE": ["DE_LU"],
    "DK": ["DK_1", "DK_2"],
    "IT": ["IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD"],
    "NO": ["NO_1", "NO_2", "NO_3", "NO_4", "NO_5"],
    "SE": ["SE_1", "SE_2", "SE_3", "SE_4"],
}
ENTSOE_START = pd.Timestamp("2014-12-01", tz="UTC")
ENTSOE_ATTEMPTS = 3


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hydro-overview"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def retrieve_pecd() -> pd.DataFrame:
    """Storage (GWh) per country and plant type, without the pumping figures."""
    pecd = pd.read_csv(io.BytesIO(download(PECD_URL)), encoding="utf-8-sig")
    variable = pecd["variable"].astype(str)
    is_storage = variable.str.contains("(GWh)", regex=False) & ~variable.str.contains(
        "pumping"
    )
    pecd = pecd[pecd["type"].isin(PECD_TYPES) & is_storage]

    storage = pd.DataFrame(
        {
            "country": pecd["zone"].str[:2].replace({"UK": "GB"}),  # e.g. NOS1, ITCN
            "type": pecd["type"].map(PECD_TYPES),
            "storage_GWh": pecd["value"].abs(),
        }
    )
    return storage.groupby(["country", "type"], as_index=False)["storage_GWh"].sum()


def stored_energy_year(client, area: str, year: int, now: pd.Timestamp) -> pd.Series:
    """Stored energy (MWh) of one area in one calendar year, indexed by week start."""
    from entsoe.exceptions import NoMatchingDataError
    from requests.exceptions import RequestException

    start = max(pd.Timestamp(f"{year}-01-01", tz="UTC"), ENTSOE_START)
    end = min(pd.Timestamp(f"{year + 1}-01-01", tz="UTC"), now)
    for attempt in range(1, ENTSOE_ATTEMPTS + 1):
        try:
            stored = client.query_aggregate_water_reservoirs_and_hydro_storage(
                area, start=start, end=end
            )
            break
        except NoMatchingDataError:
            return pd.Series(dtype=float)
        except ValueError as error:
            # entsoe-py fails like this on years before an area started reporting
            if "No objects to concatenate" in str(error):
                return pd.Series(dtype=float)
            raise
        except RequestException as error:
            # retry network and server errors; the error itself is not shown,
            # since its URL contains the token
            status = getattr(error.response, "status_code", None)
            if (status and status < 500) or attempt == ENTSOE_ATTEMPTS:
                raise RuntimeError(
                    f"ENTSO-E: {status or 'no response'}, {area} {year}"
                ) from None
            time.sleep(10 * attempt)
    if isinstance(stored, pd.DataFrame):
        stored = stored.squeeze("columns")
    stored = pd.to_numeric(stored, errors="coerce").dropna()
    return stored.tz_convert("UTC")


def weekly_stored_energy(client, area: str, now: pd.Timestamp) -> pd.Series | None:
    """Weekly stored energy (TWh) of one area, indexed by the last day of the week."""
    from entsoe.exceptions import InvalidBusinessParameterError

    try:
        years = [
            stored_energy_year(client, area, year, now)
            for year in range(ENTSOE_START.year, now.year + 1)
        ]
    except InvalidBusinessParameterError:  # area not offered
        return None
    years = [y for y in years if not y.empty]
    if not years:
        return None

    stored = pd.concat(years).sort_index()
    week_end = stored.index.tz_localize(None).normalize() + pd.Timedelta(days=6)
    stored = pd.Series(stored.to_numpy() / 1e6, index=week_end)
    return stored[~stored.index.duplicated(keep="last")]  # weeks across new year


def retrieve_entsoe_stored_energy() -> pd.DataFrame:
    """Weekly stored energy per country; bidding zones are summed where needed."""
    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=os.environ["ENTSOE_API_KEY"])
    now = pd.Timestamp.now(tz="UTC").normalize()

    frames = []
    for country in COUNTRIES:
        stored = weekly_stored_energy(client, country, now)
        if stored is None and country in BIDDING_ZONES:
            zones = {
                z: weekly_stored_energy(client, z, now) for z in BIDDING_ZONES[country]
            }
            zones = {z: s for z, s in zones.items() if s is not None}
            # only weeks that every reporting zone has, so a gap cannot lower the sum
            if zones:
                stored = pd.DataFrame(zones).dropna().sum(axis=1)
        if stored is None:
            print(country, "no data")
            continue
        print(country, f"{len(stored)} weeks, peak {stored.max():.3f} TWh")
        frames.append(
            pd.DataFrame(
                {
                    "country": country,
                    "date": stored.index.date,
                    "stored_TWh": stored.to_numpy(),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entsoe", action="store_true", help="also ENTSO-E (token)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name, url in GITHUB_FILES.items():
        (args.out_dir / name).write_bytes(download(url))
    retrieve_pecd().to_csv(
        args.out_dir / "pecd_storage_GWh.csv", index=False, float_format="%.3f"
    )
    if args.entsoe:
        retrieve_entsoe_stored_energy().to_csv(
            args.out_dir / "entsoe_stored_energy_weekly.csv",
            index=False,
            float_format="%.4f",
        )


if __name__ == "__main__":
    main()
