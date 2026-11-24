"""Download the raw inputs for the storage table into data/raw/.

Run:
    python scripts/retrieve.py                        # JRC, PyPSA-Eur file and ENTSO-E PECD (no token needed)
    python scripts/retrieve.py --entsoe               # also the ENTSO-E stored-energy series (token needed)
    python scripts/retrieve.py --out-dir some/folder  # write somewhere else, e.g. to compare with the shipped copies
    python scripts/retrieve.py --refresh              # download again even if a file or cached year is already there

Files written:
    jrc-hydro-power-plant-database.csv   JRC hydro-power-database, pinned commit
    pypsa-eur_hydro_capacities.csv       PyPSA-Eur data/hydro_capacities.csv, pinned commit
    pecd_storage_GWh.csv                 ENTSO-E PECD (Zenodo 3985078), storage summed per country and type
    entsoe_stored_energy_weekly.csv      ENTSO-E Transparency 16.1.D, weekly stored energy in TWh (--entsoe only)
    entsoe_stored_energy_status.csv      what ENTSO-E answered for each country and bidding zone (--entsoe only)

The JRC, PyPSA-Eur and PECD files are not downloaded again if they already exist (use --refresh).
The two ENTSO-E files are always written again, from the cache described below.

ENTSO-E token (only for --entsoe):
    Either set the environment variable ENTSOE_API_KEY, or put a file called .env in the project folder
    (next to README.md) with the line
        ENTSOE_API_KEY=your-token
    The token is never printed or saved anywhere else.

ENTSO-E cache:
    The stored energy is downloaded one year at a time and each year is saved in cache/entsoe/
    (e.g. cache/entsoe/AT_2015.csv). Past years are read from the cache; the current year is always
    downloaded again. If a request fails, the years already downloaded stay in the cache, so running
    the script again continues where it stopped.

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
ENTSOE_CACHE_DIR = ROOT / "cache" / "entsoe"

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
PECD_FILE = "pecd_storage_GWh.csv"
# PECD plant type -> short name in our file
PECD_TYPES = {
    "Run-of-River and pondage": "ror_pondage",
    "Reservoir": "reservoir",
    "Pump Storage - Open Loop": "mixed",
    "Pump Storage - Closed Loop": "pure",
}

# ENTSO-E stored energy: countries, and bidding zones for countries without a country-wide series
ENTSOE_FILE = "entsoe_stored_energy_weekly.csv"
ENTSOE_STATUS_FILE = "entsoe_stored_energy_status.csv"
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
ENTSOE_ATTEMPTS = 3              # tries per request before giving up
PAUSE_BETWEEN_REQUESTS_S = 0.3   # be gentle with the API (its limit is 400 requests per minute)


# ---------------------------------------------------------------------------------------------------
# Plain downloads
# ---------------------------------------------------------------------------------------------------

def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hydro-storage-pypsa-eur"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def retrieve_github_files(out_dir: Path, refresh: bool):
    for file_name, url in GITHUB_FILES.items():
        out_file = out_dir / file_name
        if out_file.exists() and not refresh:
            print("already there:", file_name)
            continue
        out_file.write_bytes(download(url))
        print("downloaded", file_name)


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
# ENTSO-E stored energy (needs a token)
# ---------------------------------------------------------------------------------------------------

class AreaNotOffered(Exception):
    """ENTSO-E does not offer this data for this area at all."""


class RequestFailed(Exception):
    """The request kept failing (network or server error); running the script again may help."""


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


def empty_MWh_series() -> pd.Series:
    return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"), name="stored_MWh")


def download_year_MWh(client, area: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Stored energy (MWh) of one area between start and end (at most one year), as ENTSO-E reports it.

    The index is the start of each week (UTC). An empty series means ENTSO-E has no data for this period.
    Raises AreaNotOffered or RequestFailed.
    """
    from entsoe.exceptions import InvalidBusinessParameterError, NoMatchingDataError
    from requests.exceptions import RequestException

    for attempt in range(1, ENTSOE_ATTEMPTS + 1):
        time.sleep(PAUSE_BETWEEN_REQUESTS_S)
        try:
            result = client.query_aggregate_water_reservoirs_and_hydro_storage(area, start=start, end=end)
        except NoMatchingDataError:
            return empty_MWh_series()
        except ValueError as error:
            # For years before an area started reporting, ENTSO-E sends a document without values,
            # and entsoe-py (0.6 and 0.7) fails on it with this message instead of NoMatchingDataError.
            if "No objects to concatenate" in str(error):
                return empty_MWh_series()
            raise
        except InvalidBusinessParameterError:
            raise AreaNotOffered from None
        except RequestException as error:
            status = getattr(error.response, "status_code", None)
            if status in (401, 403):
                raise SystemExit(f"ENTSO-E rejected the token (HTTP {status}).") from None
            if attempt == ENTSOE_ATTEMPTS:
                raise RequestFailed(f"HTTP {status}" if status else type(error).__name__) from None
            time.sleep(5 * attempt)  # network or server error: wait and try again
            continue

        if isinstance(result, pd.DataFrame):
            result = result.squeeze("columns")
        stored_MWh = pd.to_numeric(result, errors="coerce").dropna()
        stored_MWh.index = stored_MWh.index.tz_convert("UTC")
        return stored_MWh.rename("stored_MWh")


def year_MWh(client, area: str, year: int, now: pd.Timestamp, refresh: bool) -> pd.Series:
    """Stored energy (MWh) of one area in one year, from the cache if possible."""
    cache_file = ENTSOE_CACHE_DIR / f"{area}_{year}.csv"
    year_is_over = year < now.year

    if cache_file.exists() and year_is_over and not refresh:
        cached = pd.read_csv(cache_file, index_col="time")["stored_MWh"]
        cached.index = pd.to_datetime(cached.index, utc=True)
        return cached

    start = max(pd.Timestamp(f"{year}-01-01", tz="UTC"), ENTSOE_START)
    end = min(pd.Timestamp(f"{year + 1}-01-01", tz="UTC"), now)
    stored_MWh = download_year_MWh(client, area, start, end)

    # an empty year is cached as well (a file with only the header), so it is not asked again
    stored_MWh.rename_axis("time").to_csv(cache_file)
    return stored_MWh


def weekly_stored_TWh(client, area: str, now: pd.Timestamp, refresh: bool) -> tuple[pd.Series | None, str]:
    """Weekly stored energy of one country or bidding zone in TWh, indexed by the last day of the week.

    Returns the series (None if there is none) and a status text for the status file.
    """
    years = []
    for year in range(ENTSOE_START.year, now.year + 1):
        try:
            years.append(year_MWh(client, area, year, now, refresh))
        except AreaNotOffered:
            return None, "not offered for this area"
        except RequestFailed as error:
            return None, f"request failed for {year} ({error}); run again to continue"

    stored_MWh = pd.concat(years).sort_index()
    if stored_MWh.empty:
        return None, "no data"

    # ENTSO-E stamps each week with its first day; we label it with its last day (start + 6 days)
    week_end = stored_MWh.index.tz_localize(None).normalize() + pd.Timedelta(days=6)
    stored_TWh = pd.Series(stored_MWh.values / 1e6, index=week_end)
    stored_TWh = stored_TWh[~stored_TWh.index.duplicated(keep="last")]  # a week at a year boundary comes twice
    return stored_TWh, "ok"


def retrieve_entsoe_stored_energy(out_dir: Path, refresh: bool):
    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=read_entsoe_token())
    now = pd.Timestamp.now(tz="UTC").normalize()
    ENTSOE_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    per_country = []
    status = []  # one row per country or bidding zone that was asked
    for country in COUNTRIES:
        stored, country_status = weekly_stored_TWh(client, country, now, refresh)
        status.append({"country": country, "area": country, "status": country_status})

        # No country-wide series: add up the bidding zones. A week counts only if every zone
        # that has data reports that week (dropna), so a missing zone cannot lower the total.
        if stored is None and country in BIDDING_ZONES:
            zones = {}
            for zone in BIDDING_ZONES[country]:
                zone_stored, zone_status = weekly_stored_TWh(client, zone, now, refresh)
                status.append({"country": country, "area": zone, "status": zone_status})
                if zone_stored is not None:
                    zones[zone] = zone_stored
            if zones:
                stored = pd.DataFrame(zones).dropna().sum(axis=1)

        areas = "; ".join(f"{row['area']}: {row['status']}" for row in status if row["country"] == country)
        if stored is None:
            print(country, "-", areas)
            continue
        print(country, f"{len(stored)} weeks, peak {stored.max():.3f} TWh -", areas)
        per_country.append(pd.DataFrame({"country": country, "date": stored.index.date, "stored_TWh": stored.values}))

    status = pd.DataFrame(status)
    status.to_csv(out_dir / ENTSOE_STATUS_FILE, index=False)
    pd.concat(per_country).to_csv(out_dir / ENTSOE_FILE, index=False, float_format="%.4f")
    print("wrote", out_dir / ENTSOE_FILE, "and", ENTSOE_STATUS_FILE)

    failed = status[status["status"].str.startswith("request failed")]
    if not failed.empty:
        print("\nWARNING: requests failed for", ", ".join(failed["area"]),
              "- their series are missing. Run the script again; downloaded years are read from the cache.")


# ---------------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entsoe", action="store_true",
                        help="also download the ENTSO-E stored-energy series (token needed)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR,
                        help=f"folder to write to (default: {DEFAULT_OUT_DIR.relative_to(ROOT)})")
    parser.add_argument("--refresh", action="store_true",
                        help="download again even if a file or a cached ENTSO-E year is already there")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    retrieve_github_files(args.out_dir, args.refresh)
    retrieve_pecd(args.out_dir, args.refresh)
    if args.entsoe:
        retrieve_entsoe_stored_energy(args.out_dir, args.refresh)


if __name__ == "__main__":
    main()
