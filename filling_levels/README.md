# Part 2: Hydro reservoir filling levels for PyPSA-Eur

This folder is self-contained: It does not use anything from [`../storage_capacity/`](../storage_capacity/) (part 1). Some raw files are copies of those in part 1, so each part can be reproduced and reviewed on its own. All commands below should be run from this folder.

This part provides the input for a new PyPSA-Eur option, `solving: options: hydro_reservoir_level`, which sets the filling level of the hydro reservoirs at the start and end of an optimisation. The option does not exist in PyPSA-Eur yet. With `average` (mean level on that day of the year over all years) and `historical` (level on the exact date, for hindcasts), it reads [`results/hydro_filling_levels.csv`](results/hydro_filling_levels.csv). That file has one series per country with the columns `country`, `date`, `fill` (0–1), `source`, `capacity_basis`, `stored_TWh` and `capacity_TWh`, where `fill = stored_TWh / capacity_TWh`. PyPSA-Eur only reads `fill`.

## Rerunning

All inputs are already in `data/raw/` and all results in `results/`, so nothing has to be downloaded. No token is needed.

```bash
cd filling_levels
pip install -r requirements.txt
python scripts/retrieve.py                  # optional: downloads the series below into data/raw/ again
python scripts/build_filling_levels.py      # writes results/
```

`build_filling_levels.py` reads only `data/raw/`.

## Sources

- **NO, CH:** national series with their own capacity, from 2010. [NVE](https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData) (weekly), [BFE](https://ckan.opendata.swiss/perma/ogd17@bundesamt-fur-energie-bfe) (weekly).
- **All others:** stored energy from ENTSO-E as republished by [Energy-Charts](https://energy-charts.info/charts/filling_level/chart.htm?l=en&c=AT) (Fraunhofer ISE), from 2015, weekly (DE daily). It is the same stored energy as ENTSO-E Transparency 16.1.D, dated one day later (Sunday instead of Saturday). Energy-Charts also has DE, which the ENTSO-E download does not. The Energy-Charts series for CH covers only the canton of Valais and is not used.
- A series is left out if its highest value is below 0.5 TWh, it covers fewer than 8 years, or it jumps by more than half its median in one week (except known short dips in DE).

### Spain: REE replaced by Energy-Charts (v1.1)

Up to [v1.0](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.0), the series for Spain came from [REE](https://www.ree.es/en/datos/apidata) (monthly, from 2010), and its raw data was part of this repository. REE's [legal notice](https://www.ree.es/en/legal-notice-privacy-policy) allows its data for information only, not for commercial use, and does not allow reproduction or redistribution without written permission. That does not fit a file that is redistributed with PyPSA-Eur under CC BY 4.0. Since v1.1, Spain therefore comes from Energy-Charts (ENTSO-E) like most other countries (weekly, from 2015), and REE's raw data is no longer included or downloaded.

REE is still used for one figure: the capacity of the same reservoirs, 18.53 TWh, the value of part 1, which turns the Energy-Charts stored energy into a level. In v1.0, the two series differed by 0.09 TWh on average (142 weeks compared). The mean level on 1 January is 46 % instead of 48 %, on 1 April 60 % instead of 63 %, and on 1 July 61 % instead of 63 %. All other countries are unchanged.

## Licences

| Source | Countries | Terms |
|---|---|---|
| [Energy-Charts](https://energy-charts.info) (Fraunhofer ISE), stored energy from the ENTSO-E Transparency Platform | AT, BG, DE, ES, FI, FR, GR, HR, IT, PT, RO, RS, SE | CC BY 4.0, attribution energy-charts.info ([API documentation](https://api.energy-charts.info/)) |
| [NVE](https://api.nve.no/doc/magasinstatistikk/) | NO | NLOD, compatible with CC BY |
| [BFE](https://ckan.opendata.swiss/perma/ogd17@bundesamt-fur-energie-bfe) | CH | opendata.swiss "Open use. Must provide the source." |

`results/hydro_filling_levels.csv` can therefore be redistributed under CC BY 4.0 with these sources named.

## Capacity

Turning stored energy into a level needs a capacity per series (`fill = stored_TWh / capacity_TWh`). For 13 of the 15 countries this is the storage capacity of part 1, where the sources and the choice per country are explained ([part 1, how the value is chosen](../storage_capacity/README.md#how-the-recommended-value-is-chosen)). This folder does not read part 1's files; the values are set again in [`scripts/build_filling_levels.py`](scripts/build_filling_levels.py), and `capacity_basis` gives the source: `national` (published by the national operator), `national share` (stored energy ÷ a published filling percentage), `ENTSO-E` (PECD reservoir storage) or `peak` (highest stored energy; reservoirs rarely fill completely, so levels on this basis tend to be too high).

The capacity has to cover the same reservoirs as the series, otherwise `fill` is too low or goes above 1. For two countries it therefore differs from part 1:

| Code | Part 1 [TWh] | Here [TWh] | Why |
|---|--:|--:|---|
| AT | 3.27 (E-Control) | 2.66 (`national share`) | ENTSO-E covers only part of the Austrian reservoirs (highest stored energy 2.0 TWh). The capacity is the one at which the series matches the published filling percentages. |
| DE | 0.26 (ENTSO-E PECD) | 0.64 (`peak`) | The German series also contains upper basins of pumped-storage plants, which part 1 leaves out. |
RS differs by 0.005 TWh (0.651 `peak` against 0.646 PECD in part 1), which part 1 treats as rounding.

The capacity can differ from the reservoir size in PyPSA-Eur. That does not matter, because PyPSA-Eur only reads the fraction `fill`.

## Results

Level on the first day of the calendar year (1 January), hydro year (1 April) and weather year (1 July), median and range over the years:

| Code | 1 January | 1 April | 1 July | Years | Source | Capacity [TWh] | Basis |
|---|---|---|---|---|---|---|---|
| NO | 68 % (46–83) | 35 % (18–50) | 68 % (53–76) | 2010–2026 | NVE | 87.44 | national |
| SE | 62 % (53–79) | 26 % (18–49) | 67 % (60–80) | 2015–2026 | Energy-Charts (ENTSO-E) | 33.70 | national |
| ES | 49 % (26–64) | 62 % (39–82) | 65 % (40–79) | 2015–2026 | Energy-Charts (ENTSO-E) | 18.53 | national |
| RO | 65 % (40–77) | 58 % (38–83) | 92 % (66–99) | 2015–2026 | Energy-Charts (ENTSO-E) | 2.85 | peak |
| FR | 62 % (42–78) | 29 % (16–47) | 69 % (63–82) | 2015–2026 | Energy-Charts (ENTSO-E) | 3.59 | national |
| CH | 60 % (46–75) | 15 % (10–33) | 50 % (39–64) | 2010–2026 | BFE | 8.89 | national |
| IT | 47 % (34–53) | 33 % (28–44) | 56 % (43–67) | 2016–2026 | Energy-Charts (ENTSO-E) | 6.53 | national share |
| FI | 63 % (50–77) | 38 % (30–46) | 72 % (66–82) | 2015–2026 | Energy-Charts (ENTSO-E) | 5.50 | national |
| BG | 64 % (51–92) | 72 % (52–87) | 88 % (73–99) | 2015–2026 | Energy-Charts (ENTSO-E) | 2.24 | peak |
| AT | 49 % (32–63) | 17 % (12–30) | 44 % (35–51) | 2016–2026 | Energy-Charts (ENTSO-E) | 2.66 | national share |
| HR | 54 % (32–71) | 67 % (49–95) | 60 % (36–76) | 2015–2026 | Energy-Charts (ENTSO-E) | 1.40 | peak |
| PT | 58 % (35–76) | 76 % (32–92) | 75 % (31–85) | 2015–2026 | Energy-Charts (ENTSO-E) | 3.27 | national |
| GR | 55 % (48–70) | 75 % (61–87) | 76 % (62–85) | 2018–2026 | Energy-Charts (ENTSO-E) | 3.50 | ENTSO-E |
| DE | 60 % (43–76) | 28 % (14–43) | 61 % (39–75) | 2015–2026 | Energy-Charts (ENTSO-E) | 0.64 | peak |
| RS | 69 % (38–85) | 68 % (25–86) | 74 % (39–99) | 2017–2026 | Energy-Charts (ENTSO-E) | 0.65 | peak |

These 15 countries hold 195.5 of the 207.6 TWh of `E_store` in PyPSA-Eur's `data/hydro_capacities.csv`. [`countries.csv`](results/countries.csv) lists why the others are missing, [`sources.csv`](results/sources.csv) the second source per country and how well it agrees, and [`checks.csv`](results/checks.csv) single published values (national reports, press) against the series.

## Contents

| Path | What it is |
|---|---|
| `scripts/retrieve.py` | Downloads the raw inputs into `data/raw/` (no token) |
| `scripts/build_filling_levels.py` | Builds the filling levels from `data/raw/` and writes `results/` |
| `data/raw/nve_filling_weekly.csv`, `bfe_filling_weekly.csv` | National filling level series of NO and CH |
| `data/raw/energy_charts_stored_energy.csv` | [Energy-Charts](https://energy-charts.info/charts/filling_level/chart.htm?l=en&c=AT) stored energy (ENTSO-E) of every country it publishes |
| `data/raw/rte_water_reserves_weekly.csv` | [RTE](https://analysesetdonnees.rte-france.com/en/generation/hydropower) weekly water reserves, FR, to check the Energy-Charts series |
| `data/raw/pecd_storage_GWh.csv` | [ENTSO-E PECD hydro capacities](https://zenodo.org/records/3985078), summed per country and type; capacity basis `ENTSO-E` |
| `data/raw/pypsa-eur_hydro_capacities.csv` | [PyPSA-Eur](https://github.com/PyPSA/pypsa-eur/blob/109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv), commit 109fec0; only for the coverage figure above |
| `data/raw/entsoe_stored_energy_weekly.csv` | [ENTSO-E Transparency 16.1.D](https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show), weekly stored energy; copy from part 1 (download needs a token), only to compare the Swiss series |
| `results/hydro_filling_levels.csv` | Filling level series per country, the input file of the proposed PyPSA-Eur option `hydro_reservoir_level` (`average`, `historical`) |
| `results/levels_1jan.csv`, `levels_1apr.csv`, `levels_1jul.csv` | Level on 1 January, 1 April and 1 July per country and year |
| `results/countries.csv` | Included countries, source, capacity and basis, or the reason a country is left out |
| `results/sources.csv` | First and second source per country, with links and agreement |
| `results/checks.csv` | Single published values compared with the series |
