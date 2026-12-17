"""Build the filling levels of hydro reservoirs per country from data/raw.

Run:
    python scripts/build_filling_levels.py

Inputs (all in data/raw, written by `python scripts/retrieve.py`, except
entsoe_stored_energy_weekly.csv, a copy from ../storage_capacity, only to compare the Swiss series):
    nve_filling_weekly.csv, bfe_filling_weekly.csv,
    rte_water_reserves_weekly.csv, energy_charts_stored_energy.csv, pecd_storage_GWh.csv,
    pypsa-eur_hydro_capacities.csv, entsoe_stored_energy_weekly.csv

Output:
    results/hydro_filling_levels.csv, the input file of PyPSA-Eur's
        `solving: options: hydro_reservoir_level` (`average` and `historical`):
        country, date, fill, source, capacity_basis, stored_TWh, capacity_TWh, from 2010.
        fill = stored_TWh / capacity_TWh, both observed: the capacity is that of the series
        (see capacity_basis), not the reservoir size of the model. PyPSA-Eur only reads fill.
    results/levels_1jan.csv, levels_1apr.csv, levels_1jul.csv: level on the first
        day of the calendar year (1 January), the hydro year (1 April) and the weather year (1 July)
    results/countries.csv: included or not, source, capacity and basis, reason
    results/sources.csv: first and second source per country, with links
    results/checks.csv: single published values compared with the series

Filling level series:
    NO (NVE) and CH (BFE) come from national sources with reported capacity, from 2010.
    All others come from Energy-Charts (Fraunhofer ISE), stored energy from ENTSO-E, from 2015,
    weekly for most countries and daily for some (DE). The Energy-Charts series for CH covers only
    the canton of Valais and is not used.
    Until v1.0, ES came from REE (from 2010). REE's terms of use allow its data for information only,
    not for commercial use, and do not allow redistribution, so since v1.1 ES comes from Energy-Charts,
    with the capacity of the same reservoirs published by REE (one figure, as in part 1). The two series differ by
    0.09 TWh on average (142 weeks compared in v1.0).

Energy-Charts gives stored energy only. The capacity that turns it into a level is, in this order:
    `national`: capacity published nationally for the same reservoirs
    `national share`: stored energy divided by a published national filling percentage, used when
        ENTSO-E covers only part of the reservoirs in the national figure
    `ENTSO-E`: reservoir capacity in the ENTSO-E PECD data, if the highest stored energy reaches
        75-100 % of it
    `peak`: the highest stored energy since 2015. Reservoirs rarely fill completely, so levels on
        this basis tend to be too high
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
RESULTS_DIR = ROOT / "results"
TABLE_DIR = RESULTS_DIR
MODEL_FILE = RESULTS_DIR / "hydro_filling_levels.csv"

FIRST_DATE = pd.Timestamp("2010-01-01")  # first date in the model file and the tables
LAST_YEAR = pd.Timestamp.today().year

NVE_URL = "https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData"
BFE_PAGE = "https://ckan.opendata.swiss/perma/ogd17@bundesamt-fur-energie-bfe"
REE_URL = (
    "https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas"
    "?start_date=2024-01-01T00:00&end_date=2024-12-31T23:59&time_trunc=month"
)
RTE_PAGE = "https://analysesetdonnees.rte-france.com/en/generation/hydropower"
ENERGY_CHARTS_PAGE = "https://energy-charts.info/charts/filling_level/chart.htm?l=en&c={code}"
ENERGY_CHARTS_SOURCE = "Energy-Charts (ENTSO-E)"
ENTSOE_PAGE = "https://transparency.entsoe.eu/"
ENERGIFORETAGEN_URL = (
    "https://www.energiforetagen.se/4a5642/globalassets/energiforetagen/statistik/"
    "kraftlaget/aktuellt-magasinslage-sverige-veckorapport.pdf"
)
ENERGIAVIRASTO_URL = (
    "https://energiavirasto.fi/documents/11120570/199565096/"
    "S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf/"
    "8055dc33-bda9-6fef-9210-779360d409f3/"
    "S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf?t=1732688140878"
)
REN_URL = "https://datahub.ren.pt/media/bksou55z/ren-informação-semanal-do-sistema-eletroprodutor_2026_03.pdf"
RTE_STOCK_URL = "https://www.services-rte.com/en/view-data-published-by-rte/hydraulic-stock.html"
ECONTROL_URL = (
    "https://www.e-control.at/documents/1785851/1811582/E-Control-Statistikbroschuere-2025-barrierefrei.pdf"
)
TERNA_URL = "https://www.rinnovabili.it/wp-content/uploads/2026/01/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf"
BTA_URL = "https://bta.bg/en/news/bulgaria/736708-nek-managed-reservoirs-full-at-nearly-65-of-capacity"
ZF_URL = (
    "https://www.zf.ro/companii/energie/"
    "cum-arata-energia-romaniei-in-prag-de-iarna-lacurile-hidroelectrica-22516153"
)
ENERGYPRESS_URL = "https://energypress.eu/elevated-reservoir-levels-offering-early-summer-energy-security/"

# requirements for an Energy-Charts series
MIN_PEAK_TWH = 0.5
MIN_YEARS = 8
MAX_WEEKLY_JUMP = 0.5  # largest weekly change as a share of the median
PECD_RANGE = (0.75, 1.0)  # highest stored energy / PECD capacity
MATCH_DAYS = 8  # largest distance between a published value and the series
# series kept despite single large jumps: short reporting dips in an otherwise smooth series
KNOWN_DIPS = {
    # daily series; one step of 51 % of the median in 4,343 days. Dips on 6-20 May 2015
    # (0.21 -> 0.08 -> 0.33 TWh) and 2-3 July 2016 (0.44 -> 0.31 -> 0.49 TWh); neither
    # touches 1 January, 1 April or 1 July
    "DE",
}

COUNTRIES = {
    "AL": "Albania", "AT": "Austria", "BA": "Bosnia and Herzegovina", "BE": "Belgium", "BG": "Bulgaria",
    "CH": "Switzerland", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "ES": "Spain",
    "FI": "Finland", "FR": "France", "GB": "United Kingdom", "GR": "Greece", "HR": "Croatia", "HU": "Hungary",
    "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "ME": "Montenegro",
    "MK": "North Macedonia", "NL": "Netherlands", "NO": "Norway", "PL": "Poland", "PT": "Portugal",
    "RO": "Romania", "RS": "Serbia", "SE": "Sweden", "SI": "Slovenia", "SK": "Slovakia", "XK": "Kosovo",
}

# published national values: date, filling level in %, stored energy in TWh
NATIONAL_VALUES = [
    ("SE", "2026-11-08", 79.3, 26.605, "Energiföretagen", ENERGIFORETAGEN_URL),
    ("PT", "2026-01-18", 69.0, 2.254, "REN", REN_URL),
    ("PT", "2025-01-19", 61.0, 1.997, "REN", REN_URL),
    ("AT", "2023-12-31", 57.9, 1.888, "E-Control", ECONTROL_URL),
    ("IT", "2025-12-31", 34.1, None, "Terna", TERNA_URL),
    ("IT", "2024-12-31", 46.0, None, "Terna", TERNA_URL),
    ("BG", "2024-09-04", 64.8, None, "BTA, quoting the energy ministry", BTA_URL),
    ("RO", "2024-10-15", 75.0, None, "Ziarul Financiar", ZF_URL),
    ("GR", "2023-06-04", None, 3.0, "Energypress", ENERGYPRESS_URL),
    ("GR", "2022-06-05", None, 2.94, "Energypress", ENERGYPRESS_URL),
]

# capacity published nationally, in TWh
NATIONAL_CAPACITY = {
    "SE": (33.7, "Energiföretagen", ENERGIFORETAGEN_URL),
    "FI": (5.5, "Energiavirasto", ENERGIAVIRASTO_URL),
    "PT": (2.254 / 0.69, "REN (stored energy and % of maximum)", REN_URL),
    "AT": (3.266, "E-Control", ECONTROL_URL),
    # maximum stock of lake-type reservoirs, 3591 GWh; the ENTSO-E series is RTE's own stock series
    "FR": (3.591, "RTE hydraulic stock", RTE_STOCK_URL),
    # capacity of the hydroelectric reserves (annual + hyperannual), the value of part 1
    "ES": (18.5256, "REE", REE_URL),
}
# the national figure covers the same reservoirs as the ENTSO-E series
SAME_RESERVOIRS = {"SE", "FI", "PT", "FR", "ES"}
# capacity of the ENTSO-E series follows from published filling percentages
USE_NATIONAL_SHARE = {"AT", "IT"}

SECOND_SOURCES = {
    "NO": (ENERGY_CHARTS_SOURCE, ENERGY_CHARTS_PAGE.format(code="NO"), "weekly series"),
    "CH": ("ENTSO-E (data/raw/entsoe_stored_energy_weekly.csv)", ENTSOE_PAGE, "weekly series"),
    "ES": ("REE (compared once, data not included)", REE_URL, "monthly series"),
    "SE": ("Energiföretagen", ENERGIFORETAGEN_URL, "weekly report"),
    "FR": ("RTE", RTE_PAGE, "weekly series"),
    "IT": ("Terna monthly report", TERNA_URL, "monthly report"),
    "AT": ("E-Control statistics brochure", ECONTROL_URL, "annual report"),
    "PT": ("REN weekly report", REN_URL, "weekly report"),
    "RO": ("Ziarul Financiar", ZF_URL, "press"),
    "BG": ("BTA, quoting the energy ministry", BTA_URL, "press"),
    "GR": ("Energypress", ENERGYPRESS_URL, "press"),
}


# ---------------------------------------------------------------------------------------------------
# Reading data/raw
# ---------------------------------------------------------------------------------------------------

def read_raw(name: str) -> pd.DataFrame:
    return pd.read_csv(RAW_DIR / name, parse_dates=["date"])


def national_series() -> pd.DataFrame:
    """NO and CH with filling level, stored energy and capacity (TWh)."""
    nve = read_raw("nve_filling_weekly.csv").assign(country="NO", frequency="weekly", source="NVE")
    bfe = read_raw("bfe_filling_weekly.csv")
    bfe = bfe.assign(country="CH", fill=bfe["stored_TWh"] / bfe["capacity_TWh"], frequency="weekly", source="BFE")
    columns = ["country", "date", "fill", "stored_TWh", "capacity_TWh", "frequency", "source"]
    return pd.concat([nve[columns], bfe[columns]], ignore_index=True)


def energy_charts_series() -> dict[str, pd.Series]:
    """Stored energy (TWh) per country that Energy-Charts publishes."""
    df = read_raw("energy_charts_stored_energy.csv")
    return {code: group.set_index("date")["stored_TWh"].sort_index() for code, group in df.groupby("country")}


def rte_stored() -> pd.Series:
    return read_raw("rte_water_reserves_weekly.csv").set_index("date")["stored_TWh"]


def pecd_capacity() -> pd.Series:
    """Reservoir storage per country in the ENTSO-E PECD data, in TWh."""
    df = pd.read_csv(RAW_DIR / "pecd_storage_GWh.csv").query("type == 'reservoir'")
    return df.set_index("country")["storage_GWh"] / 1e3


def pypsa_eur_capacity() -> pd.Series:
    """E_store[TWh] of PyPSA-Eur's data/hydro_capacities.csv."""
    df = pd.read_csv(RAW_DIR / "pypsa-eur_hydro_capacities.csv", comment="#", na_values="-", index_col=0)
    return df["E_store[TWh]"]


# ---------------------------------------------------------------------------------------------------
# Energy-Charts: checks and capacity
# ---------------------------------------------------------------------------------------------------

def frequency(series: pd.Series) -> str:
    step = series.index.to_series().diff().median()
    if step == pd.Timedelta(days=1):
        return "daily"
    if step == pd.Timedelta(days=7):
        return "weekly"
    return f"every {step}"


def rejection_reason(code: str, stored: pd.Series) -> str | None:
    if frequency(stored) not in ("daily", "weekly"):
        return "neither a daily nor a weekly series"
    if stored.max() < MIN_PEAK_TWH:
        return f"only {stored.max():.2f} TWh reported at most"
    years = (stored.index[-1] - stored.index[0]).days / 365.25
    if years < MIN_YEARS:
        return f"only {years:.1f} years of data"
    jump = stored.diff().abs().max() / stored.median()
    if jump > MAX_WEEKLY_JUMP and code not in KNOWN_DIPS:
        return "implausible jumps between weeks"
    return None


def nearest(series: pd.Series, date: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
    position = series.index.get_indexer([date], method="nearest")[0]
    found = series.index[position]
    if abs(found - date) > pd.Timedelta(days=MATCH_DAYS):
        return None
    return found, float(series.iloc[position])


def share_capacity(code: str, stored: pd.Series) -> float:
    """Capacity at which the series matches the published filling percentages."""
    values = []
    for country, date, percent, *_ in NATIONAL_VALUES:
        if country == code and percent:
            match = nearest(stored, pd.Timestamp(date))
            if match:
                values.append(match[1] / (percent / 100))
    return sum(values) / len(values)


def choose_capacity(code: str, stored: pd.Series, pecd: pd.Series):
    peak = stored.max()
    if code in SAME_RESERVOIRS:
        return NATIONAL_CAPACITY[code][0], "national"
    if code in USE_NATIONAL_SHARE:
        return share_capacity(code, stored), "national share"
    entsoe = pecd.get(code)
    if entsoe and PECD_RANGE[0] <= peak / entsoe <= PECD_RANGE[1]:
        return float(entsoe), "ENTSO-E"
    return peak, "peak"


def energy_charts(series: dict[str, pd.Series], pecd: pd.Series, national: set[str]):
    frames, status, peaks, used = [], [], {}, {}
    for code, name in COUNTRIES.items():
        if code in national:
            continue
        row = {"country": code, "name": name}
        stored = series.get(code)
        if stored is None:
            status.append({**row, "status": "unavailable", "reason": "not published"})
            continue
        peaks[code] = stored.max()
        reason = rejection_reason(code, stored)
        if reason:
            status.append({**row, "status": "excluded", "reason": reason})
            continue

        capacity, basis = choose_capacity(code, stored, pecd)
        used[code] = stored
        status.append({
            **row,
            "status": "included",
            "source": ENERGY_CHARTS_SOURCE,
            "capacity_TWh": capacity,
            "capacity_basis": basis,
            "frequency": frequency(stored),
        })
        frames.append(pd.DataFrame({
            "country": code,
            "date": stored.index,
            "fill": (stored / capacity).values,
            "stored_TWh": stored.values,
            "capacity_TWh": capacity,
            "frequency": frequency(stored),
            "source": ENERGY_CHARTS_SOURCE,
        }))
    return pd.concat(frames, ignore_index=True), status, peaks, used


# ---------------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------------

def level_on(df: pd.DataFrame, month: int, column: str) -> pd.DataFrame:
    """Level on the 1st of `month` in every year, interpolated in time.

    Up to 7 days before the first value of a series, that value is used.
    """
    rows = []
    for country, group in df.groupby("country"):
        fill = group.set_index("date")["fill"].sort_index()
        fill = fill[~fill.index.duplicated()]
        for year in range(FIRST_DATE.year, LAST_YEAR + 1):
            day = pd.Timestamp(year=year, month=month, day=1)
            if day > fill.index[-1]:
                continue
            if day < fill.index[0]:
                if fill.index[0] - day > pd.Timedelta(days=7):
                    continue
                value = fill.iloc[0]
            else:
                combined = fill.reindex(fill.index.union([day]))
                value = combined.interpolate("time").loc[day]
            rows.append({"country": country, "year": year, column: value})
    return pd.DataFrame(rows)


def series_agreement(first: pd.Series, second: pd.Series) -> str:
    first = first.sort_index().rename("first").rename_axis("date").reset_index()
    second = second.sort_index().rename("second").rename_axis("date").reset_index()
    merged = pd.merge_asof(second, first, on="date", direction="nearest", tolerance=pd.Timedelta(days=3)).dropna()
    difference = (merged["first"] - merged["second"]).abs().mean()
    return f"Mean difference {difference:.2f} TWh over {len(merged)} values"


def national_checks(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for code, date, percent, stored, publisher, url in NATIONAL_VALUES:
        group = df[df["country"] == code].set_index("date").sort_index()
        day = pd.Timestamp(date)
        position = group.index.get_indexer([day], method="nearest")[0]
        found = group.index[position]
        if abs(found - day) > pd.Timedelta(days=MATCH_DAYS):
            continue
        row = group.iloc[position]
        series_percent = row["fill"] * 100
        rows.append({
            "country": code,
            "name": COUNTRIES[code],
            "date": day.date(),
            "publisher": publisher,
            "url": url,
            "national_percent": percent,
            "series_percent": series_percent,
            "difference_points": series_percent - percent if percent else None,
            "national_TWh": stored,
            "series_TWh": row["stored_TWh"],
            "difference_TWh": row["stored_TWh"] - stored if stored else None,
            "role": "sets the capacity" if code in USE_NATIONAL_SHARE else "independent check",
        })
    return pd.DataFrame(rows)


def check_summary(code: str, found: pd.DataFrame) -> str:
    if code in USE_NATIONAL_SHARE:
        implied = found["series_TWh"] / (found["national_percent"] / 100)
        if len(found) == 1:
            return "Capacity derived from this value, so it is not an independent check"
        return (
            f"Capacity derived from {len(found)} published values, which imply "
            f"{implied.min():.2f} to {implied.max():.2f} TWh"
        )
    parts = []
    if found["difference_points"].notna().any():
        parts.append(f"up to {found['difference_points'].abs().max():.1f} points")
    if found["difference_TWh"].notna().any():
        parts.append(f"up to {found['difference_TWh'].abs().max():.2f} TWh")
    return f"{len(found)} published value(s) differ by " + " and ".join(parts)


def source_table(status, checks, agreements) -> pd.DataFrame:
    first_sources = {
        "NO": ("NVE", NVE_URL, "weekly series"),
        "CH": ("BFE", BFE_PAGE, "weekly series"),
    }
    rows = []
    for item in status:
        if item["status"] != "included":
            continue
        code = item["country"]
        first = first_sources.get(
            code,
            (ENERGY_CHARTS_SOURCE, ENERGY_CHARTS_PAGE.format(code=code), f"{item.get('frequency', 'weekly')} series"),
        )
        second = SECOND_SOURCES.get(code, ("None found", "", "none"))
        agreement = agreements.get(code, "")
        found = checks[checks["country"] == code]
        if not agreement and not found.empty:
            agreement = check_summary(code, found)
        rows.append({
            "country": item["name"],
            "first_source": first[0],
            "first_url": first[1],
            "first_type": first[2],
            "second_source": second[0],
            "second_url": second[1],
            "second_type": second[2],
            "agreement": agreement,
        })
    return pd.DataFrame(rows)


def main():
    national = national_series()
    status = [
        {
            "country": code,
            "name": COUNTRIES[code],
            "status": "included",
            "source": group["source"].iloc[0],
            "capacity_TWh": group.sort_values("date")["capacity_TWh"].iloc[-1],
            "capacity_basis": "national",
        }
        for code, group in national.groupby("country")
    ]
    series = energy_charts_series()
    others, other_status, peaks, used = energy_charts(series, pecd_capacity(), set(national["country"]))
    status += other_status

    df = pd.concat([national, others], ignore_index=True).sort_values(["country", "date"])
    checks = national_checks(df)
    agreements = {"FR": series_agreement(used["FR"], rte_stored())}
    agreements["NO"] = series_agreement(series["NO"], df[df["country"] == "NO"].set_index("date")["stored_TWh"])
    # ES: REE's data is not redistributed (terms of use), so this is the result of the comparison in v1.0
    agreements["ES"] = "Mean difference 0.09 TWh over 142 values (compared in v1.0)"
    # CH: Energy-Charts covers only the canton of Valais, so compare with the ENTSO-E series instead
    entsoe = read_raw("entsoe_stored_energy_weekly.csv").query("country == 'CH'").set_index("date")["stored_TWh"]
    agreements["CH"] = series_agreement(entsoe, df[df["country"] == "CH"].set_index("date")["stored_TWh"])
    sources = source_table(status, checks, agreements)

    file = pypsa_eur_capacity()
    countries = pd.DataFrame(status)
    countries["pypsa_eur_file_TWh"] = countries["country"].map(file)
    countries = countries.sort_values(
        ["pypsa_eur_file_TWh", "country"], ascending=[False, True], na_position="last"
    ).reindex(columns=[
        "country", "name", "status", "source", "capacity_TWh", "capacity_basis", "pypsa_eur_file_TWh", "reason",
    ])

    # the file for PyPSA-Eur, from 2010 (NO, CH) or 2015 (Energy-Charts)
    basis = countries.set_index("country")["capacity_basis"]
    model = df.loc[df["date"] >= FIRST_DATE, ["country", "date", "fill", "source"]]
    model["capacity_basis"] = model["country"].map(basis)
    model[["stored_TWh", "capacity_TWh"]] = df.loc[model.index, ["stored_TWh", "capacity_TWh"]]
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    model.to_csv(MODEL_FILE, index=False, float_format="%.4f")

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    tables = {
        "levels_1jan.csv": level_on(df, 1, "fill_1jan"),
        "levels_1apr.csv": level_on(df, 4, "fill_1apr"),
        "levels_1jul.csv": level_on(df, 7, "fill_1jul"),
        "countries.csv": countries,
        "sources.csv": sources,
        "checks.csv": checks,
    }
    for name, table in tables.items():
        table.to_csv(TABLE_DIR / name, index=False, float_format="%.4f")

    included = countries.query("status == 'included'")["pypsa_eur_file_TWh"].sum()
    print(f"wrote {MODEL_FILE.relative_to(ROOT)}: {model['country'].nunique()} countries, "
          f"{included:.1f} of {file.sum():.1f} TWh of E_store in PyPSA-Eur's data/hydro_capacities.csv")
    for name in ["levels_1jan.csv", "levels_1apr.csv", "levels_1jul.csv"]:
        table = tables[name]
        column = table.columns[-1]
        print(f"\n{column}: median over the years")
        print(table.groupby("country")[column].agg(["median", "min", "max", "count"]).to_string(float_format="%.3f"))


if __name__ == "__main__":
    main()
