"""Download the raw inputs for the storage table into data/raw/.

Run:
    python scripts/retrieve.py                        # JRC, PyPSA-Eur file and ENTSO-E PECD (no token needed)
    python scripts/retrieve.py --entsoe               # also the ENTSO-E stored-energy series (token needed)
    python scripts/retrieve.py --out-dir some/folder  # write somewhere else, e.g. to compare with the shipped copies

Files written:
    jrc-hydro-power-plant-database.csv   JRC hydro-power-database, pinned commit
    pypsa-eur_hydro_capacities.csv       PyPSA-Eur data/hydro_capacities.csv, pinned commit
    pecd_storage_GWh.csv                 ENTSO-E PECD (Zenodo 3985078), storage summed per country and type
    entsoe_stored_energy_weekly.csv      ENTSO-E Transparency 16.1.D, weekly stored energy in TWh (--entsoe only)

ENTSO-E token (only for --entsoe):
    Either set the environment variable ENTSOE_API_KEY, or put a file called .env in the project folder
    (next to README.md) with the line
        ENTSOE_API_KEY=your-token
    The token is never printed or saved anywhere else.

The copies shipped in data/raw/ were made with this code (the ENTSO-E series on 21 Nov 2026).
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
ENV_FILE = ROOT / ".env"

# Files copied as they are, from pinned commits so the content cannot change
GITHUB_FILES = {
    "jrc-hydro-power-plant-database.csv":
        "https://raw.githubusercontent.com/energy-modelling-toolkit/hydro-power-database/"
        "3e8a8378289679073208b39825a99de5ab8b05f5/data/jrc-hydro-power-plant-database.csv",
    "pypsa-eur_hydro_capacities.csv":
        "https://raw.githubusercontent.com/PyPSA/pypsa-eur/"
        "109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv",
}

# ENTSO-E Pan-European Climate Database (PECD) hydro capacities on Zenodo
PECD_URL = "https://zenodo.org/records/3985078/files/PECD-hydro-capacities.csv?download=1"
# PECD plant type -> short name in our file
PECD_TYPES = {
    "Run-of-River and pondage": "ror_pondage",
    "Reservoir": "reservoir",
    "Pump Storage - Open Loop": "mixed",
    "Pump Storage - Closed Loop": "pure",
}

# ENTSO-E stored energy: countries, and bidding zones for countries without a country-wide series
COUNTRIES = ["AL", "AT", "BA", "BE", "BG", "CH", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU",
             "IE", "IT", "LT", "LU", "LV", "ME", "MK", "NL", "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "XK"]
BIDDING_ZONES = {
    "DE": ["DE_LU"],
    "DK": ["DK_1", "DK_2"],
    "IT": ["IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD"],
    "NO": ["NO_1", "NO_2", "NO_3", "NO_4", "NO_5"],
    "SE": ["SE_1", "SE_2", "SE_3", "SE_4"],
}
ENTSOE_START = pd.Timestamp("2014-12-01", tz="UTC")
ENTSOE_ATTEMPTS = 3            # tries per request before giving up on an area
PAUSE_BETWEEN_COUNTRIES_S = 0.5  # be gentle with the API


# ---------------------------------------------------------------------------------------------------
# Plain downloads
# ---------------------------------------------------------------------------------------------------

def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hydro-storage-pypsa-eur"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def retrieve_github_files(out_dir: Path):
    for file_name, url in GITHUB_FILES.items():
        (out_dir / file_name).write_bytes(download(url))
        print("downloaded", file_name)


def retrieve_pecd(out_dir: Path):
    """Storage (GWh) per country and plant type from the PECD hydro capacities."""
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

    storage.to_csv(out_dir / "pecd_storage_GWh.csv", index=False, float_format="%.3f")
    print("downloaded ENTSO-E PECD:", len(storage), "rows")


# ---------------------------------------------------------------------------------------------------
# ENTSO-E stored energy (needs a token)
# ---------------------------------------------------------------------------------------------------

def read_entsoe_token() -> str:
    """The token from the environment variable ENTSOE_API_KEY, or else from the .env file."""
    token = os.environ.get("ENTSOE_API_KEY", "").strip()

    if not token and ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "ENTSOE_API_KEY":
                token = value.strip().strip("\"'")

    if not token:
        raise SystemExit(f"No ENTSO-E token: set ENTSOE_API_KEY or add the line ENTSOE_API_KEY=... to {ENV_FILE}")
    return token


def query_weekly_stored_TWh(client, area: str, end: pd.Timestamp) -> pd.Series | None:
    """Weekly stored energy of one country or bidding zone in TWh, indexed by the last day of the week.

    Returns None if ENTSO-E has no data for the area or the request keeps failing.
    """
    from entsoe.exceptions import InvalidBusinessParameterError, NoMatchingDataError

    for attempt in range(1, ENTSOE_ATTEMPTS + 1):
        try:
            stored = client.query_aggregate_water_reservoirs_and_hydro_storage(area, start=ENTSOE_START, end=end)
            break
        except (NoMatchingDataError, InvalidBusinessParameterError):
            return None  # ENTSO-E has nothing for this area
        except Exception:
            if attempt == ENTSOE_ATTEMPTS:
                return None
            time.sleep(5 * attempt)  # network or server error: wait and try again

    if isinstance(stored, pd.DataFrame):
        stored = stored.squeeze("columns")
    stored_MWh = pd.to_numeric(stored, errors="coerce").dropna().sort_index()
    if stored_MWh.empty:
        return None

    # ENTSO-E stamps each week with its first day; we label it with its last day (start + 6 days)
    week_end = stored_MWh.index.tz_convert("UTC").tz_localize(None).normalize() + pd.Timedelta(days=6)
    stored_TWh = pd.Series(stored_MWh.values / 1e6, index=week_end)
    return stored_TWh[~stored_TWh.index.duplicated(keep="last")]


def retrieve_entsoe_stored_energy(out_dir: Path):
    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=read_entsoe_token())
    end = pd.Timestamp.now(tz="UTC").normalize()

    per_country = []
    for country in COUNTRIES:
        stored = query_weekly_stored_TWh(client, country, end)
        time.sleep(PAUSE_BETWEEN_COUNTRIES_S)

        # No country-wide series: add up the bidding zones. A week counts only if every zone
        # that has data reports that week (dropna), so a missing zone cannot lower the total.
        if stored is None and country in BIDDING_ZONES:
            zones = {}
            for zone in BIDDING_ZONES[country]:
                zone_stored = query_weekly_stored_TWh(client, zone, end)
                if zone_stored is not None:
                    zones[zone] = zone_stored
            if zones:
                stored = pd.DataFrame(zones).dropna().sum(axis=1)

        if stored is None:
            print(country, "no data")
            continue
        print(country, f"{len(stored)} weeks, peak {stored.max():.3f} TWh")
        per_country.append(pd.DataFrame({"country": country, "date": stored.index.date, "stored_TWh": stored.values}))

    out_file = out_dir / "entsoe_stored_energy_weekly.csv"
    pd.concat(per_country).to_csv(out_file, index=False, float_format="%.4f")
    print("wrote", out_file)


# ---------------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entsoe", action="store_true",
                        help="also download the ENTSO-E stored-energy series (token needed)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR,
                        help=f"folder to write to (default: {DEFAULT_OUT_DIR.relative_to(ROOT)})")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    retrieve_github_files(args.out_dir)
    retrieve_pecd(args.out_dir)
    if args.entsoe:
        retrieve_entsoe_stored_energy(args.out_dir)


if __name__ == "__main__":
    main()
