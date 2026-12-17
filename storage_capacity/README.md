# Part 1: Hydro reservoir storage capacity (E_store) for PyPSA-Eur

This folder is self-contained: it has its own inputs, scripts and results and does not use anything from [`../filling_levels/`](../filling_levels/) (part 2). Run all commands below from this folder.

PyPSA-Eur takes the reservoir energy storage per country, `E_store[TWh]`, from its file `data/hydro_capacities.csv` and uses it to set how many hours the reservoir hydro plants can run at full output (`max_hours`). The file has no traceable source ([#1718](https://github.com/PyPSA/pypsa-eur/issues/1718)). [#1279](https://github.com/PyPSA/pypsa-eur/pull/1279) proposes removing the file and filling the missing storage durations with a per-country duration quantile (24 h where none is available); in that discussion the JRC hydro-power-database was suggested as a replacement source. This part compares `E_store` country by country with national operators, ENTSO-E, Quaranta et al. (2024) and JRC, recommends a value with a documented source for each country, and writes an updated file, [`results/hydro_capacities.csv`](results/hydro_capacities.csv). Most of the values were collected by hand from reports and websites, and every source is linked. No single dataset provides data of the quality needed.

## Proposal

As proposed in the comment on [#1718](https://github.com/PyPSA/pypsa-eur/issues/1718):

1. Replace `E_store[TWh]` in `data/hydro_capacities.csv` with the recommended values and add a column `E_store_source` with the source per country. AL, ME and MK are added; the other columns are unchanged. The ready file is [`results/hydro_capacities.csv`](results/hydro_capacities.csv).
2. Lower or remove the 0.2 TWh minimum (`clip(lower=0.2)`) in `add_electricity.py`, so that countries with little reservoir capacity keep their documented value (see [Figure](#figure)). 
3. Close [#1279](https://github.com/PyPSA/pypsa-eur/pull/1279) in favour of this, and close [#1718](https://github.com/PyPSA/pypsa-eur/issues/1718) with the update.
4. Leave `p_nom_discharge[GW]`, `p_nom_store[GW]` and `InflowHourlyAvg[GWh]` unchanged for now; I am still waiting for feedback if we can remove these or not.

## Rerunning

All inputs are already in `data/` and all results in `results/`, so nothing has to be downloaded. 

**Only the notebook** (no download, no token):

```bash
cd storage_capacity
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace storage_overview.ipynb
```

The notebook runs `scripts/build_table.py`, which writes `results/storage_table.csv` and `results/hydro_capacities.csv`, and then draws the figure and the table below.

**Downloading all inputs again:**

1. Install the packages: `pip install -r requirements.txt`.
2. Get an ENTSO-E token (register on the [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/). Put the token in a file `.env` in this folder with the line `ENTSOE_API_KEY=your-token`. `.env` is git-ignored.
3. Download: `python scripts/retrieve.py --entsoe --refresh`. This replaces the files in `data/raw/`. Without `--refresh`, files that are already there are kept.
4. Recompute the Spanish and Italian values, which are calculated rather than published (see below): `python scripts/national_calculations.py --write`. Without `--write` it only prints the calculation and compares it with `data/manual/`.
5. Run the notebook as above.


## Results

### How the recommended value is chosen

For each country the first of these that has a value is used (the rules are in [`scripts/build_table.py`](scripts/build_table.py)):

1. a figure published by the national operator or statistics office, or by an industry association (GB). For ES, REE publishes the stored energy and the filling share each month, so the capacity is stored ÷ share ([`scripts/national_calculations.py`](scripts/national_calculations.py));
2. a documented manual choice ([`data/manual/storage_choices.csv`](data/manual/storage_choices.csv)):
    - IT and MK, where the operator publishes only the filling percentage, so the capacity is the ENTSO-E stored energy ÷ that percentage (see [`scripts/national_calculations.py`](scripts/national_calculations.py)). IT: [Terna](<https://download.terna.it/terna/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf>), 34.1 % at the end of 2025 and 46.0 % at the end of 2024 give 6.53 TWh. MK: [ESM](<https://serbia-energy.eu/north-macedonia-faces-critically-low-hydropower-reserves-amid-prolonged-drought/>), 21 % on 6 November 2025 gives 0.59 TWh; ENTSO-E's stored energy that week (0.125 TWh) equals ESM's own figure (124 GWh).
    - HR and ME, where ENTSO-E PECD (2.05 and 1.78 TWh) is 1.5 and 3.5 times the highest weekly stored energy ever reported to ENTSO-E, so that highest week is used (1.40 and 0.51 TWh), a lower bound of the capacity. For ME, EPCG's figures support it: [275 GWh for HPP Piva](<https://epcg-bg.com/wp-content/uploads/2023/11/EPCG-Prezentacija-Web-ENG.pdf>), and about [160 GWh in the reservoirs of HPP Perućica at levels over 80 %](<https://montenegrobusiness.eu/montenegros-epcg-secures-75-of-power-needs-during-pljevlja-thermal-power-plant-shutdown/>).
3. ENTSO-E PECD reservoir storage, if at least 0.05 TWh;
4. the ENTSO-E figure quoted by Quaranta et al. 2024, if at least 0.05 TWh;
5. the technical estimate of Quaranta et al. 2024;
6. the JRC plant sum.

If the highest weekly stored energy reported to ENTSO-E is higher than that value, it is used instead (except for the manual choices), because a reservoir cannot hold more than its capacity.

- Pure pumped storage is left out of every source, because PyPSA-Eur models it separately with its own `max_hours`. From JRC only the reservoir plants are used, because the pump capacity is missing for many pumped-storage plants, so mixed and pure plants cannot be told apart.
- The highest ENTSO-E stored energy is a lower bound of the capacity. Quaranta et al. exclude cascades, so their estimate is also a lower bound.

### Figure

![Hydro reservoir storage per country by source](results/storage_by_source.png)

One row per country, sorted by the recommended value (orange cross), on a logarithmic axis. PyPSA-Eur raises every `E_store` below 0.2 TWh to 0.2 TWh (`E_store[TWh].clip(lower=0.2)` in `add_electricity.py`); the grey band marks that range. DK, EE, NL and XK are not plotted, because no source has a value above zero for them.

### Table

All values in TWh. Links go to the source document; the full table is in [the notebook](storage_overview.ipynb) and in [`results/storage_table.csv`](results/storage_table.csv).

| Code | Country | PyPSA-Eur file | Recommended | Basis | National | National source | ENTSO-E PECD | ENTSO-E highest stored | Quaranta technical | JRC plants |
|---|---|--:|--:|---|--:|---|--:|--:|--:|--:|
| NO | Norway | 84.400 | 87.438 | national operator | 87.438 | [NVE reservoir statistics](<https://www.nve.no/energi/analyser-og-statistikk/magasinstatistikk/>) | 0.000 | 83.251 | – | 82.266 |
| SE | Sweden | 33.800 | 33.700 | national operator | 33.700 | [Energiföretagen weekly reservoir report](<https://www.energiforetagen.se/4a5642/globalassets/energiforetagen/statistik/kraftlaget/aktuellt-magasinslage-sverige-veckorapport.pdf>) | 33.247 | 30.694 | 4.968 | 0.000 |
| ES | Spain | 18.400 | 18.526 | national operator | 18.526 | [REE hydroelectric reserves (annual + hyperannual reservoirs)](<https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas?start_date=2026-01-01T00:00&end_date=2026-12-31T23:59&time_trunc=month>) | 11.840 | 15.495 | 9.932 | 4.098 |
| CH | Switzerland | 8.400 | 8.895 | national operator | 8.895 | [BFE weekly report on reservoir content](<https://pubdb.bfe.admin.ch/de/publication/download/12445>) | 8.155 | 7.600 | – | 1.803 |
| IT | Italy | 7.900 | 6.526 | [national share](<https://download.terna.it/terna/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf>) | – |  | 5.649 | 4.409 | 2.077 | 3.092 |
| FI | Finland | 5.500 | 5.500 | national operator | 5.500 | [Energiavirasto, Sähkön toimitusvarmuus vuonna 2024, p. 7](<https://energiavirasto.fi/documents/11120570/199565096/S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf/8055dc33-bda9-6fef-9210-779360d409f3/S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf>) | 5.530 | 4.512 | 0.689 | 0.000 |
| FR | France | 9.800 | 3.591 | national operator | 3.591 | [RTE hydraulic stock](<https://www.services-rte.com/en/view-data-published-by-rte/hydraulic-stock.html>) | 10.000 | 3.179 | 2.410 | 2.126 |
| GR | Greece | 2.300 | 3.500 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 3.500 | 3.060 | 0.639 | 1.855 |
| PT | Portugal | 2.600 | 3.267 | national operator | 3.267 | [REN weekly information on the electricity system](<https://datahub.ren.pt/media/bksou55z/ren-informação-semanal-do-sistema-eletroprodutor_2026_03.pdf>) | 1.187 | 3.116 | 0.437 | 1.097 |
| AT | Austria | 3.200 | 3.266 | national operator | 3.266 | [E-Control, Statistikbroschüre 2025, p. 10](<https://www.e-control.at/documents/1785851/1811582/E-Control-Statistikbroschuere-2025-barrierefrei.pdf>) | 0.762 | 2.001 | 0.552 | 1.545 |
| RO | Romania | 12.100 | 2.850 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 2.142 | 2.850 | 1.019 | 0.000 |
| BG | Bulgaria | 4.000 | 2.241 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 0.843 | 2.241 | 1.177 | 0.000 |
| BA | Bosnia and Herzegovina | 2.500 | 1.669 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 1.669 | – | – | 0.000 |
| AL | Albania | – | 1.522 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 1.450 | 1.522 | – | 0.062 |
| HR | Croatia | 2.800 | 1.404 | [highest stored](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 2.046 | 1.404 | 0.551 | 0.000 |
| GB | United Kingdom | 0.000 | 0.900 | industry association | 0.900 | [British Hydropower Association manifesto 2024](<https://british-hydro.org/wp-content/uploads/2024/01/BHA-Manifesto-1.pdf>) | 0.000 | – | – | 0.000 |
| RS | Serbia | 0.000 | 0.646 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 0.646 | 0.651 | – | 0.646 |
| MK | North Macedonia | – | 0.594 | [national share](<https://serbia-energy.eu/north-macedonia-faces-critically-low-hydropower-reserves-amid-prolonged-drought/>) | – |  | 1.188 | 0.470 | – | 0.000 |
| ME | Montenegro | – | 0.505 | [highest stored](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 1.778 | 0.505 | – | 0.003 |
| DE | Germany | 0.300 | 0.258 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 0.258 | – | 0.081 | 0.000 |
| CZ | Czechia | 1.500 | 0.202 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.002 | – | 0.202 | 0.000 |
| PL | Poland | 1.600 | 0.065 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.001 | – | 0.065 | 0.001 |
| SK | Slovakia | 2.200 | 0.046 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.046 | 0.000 |
| LV | Latvia | 1.800 | 0.038 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.016 | 0.011 | 0.038 | 0.046 |
| LT | Lithuania | 0.200 | 0.019 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | 0.012 | 0.019 | 0.000 |
| BE | Belgium | 0.000 | 0.013 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.013 | 0.000 |
| IE | Ireland | 0.000 | 0.013 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.013 | 0.000 |
| HU | Hungary | 0.100 | 0.009 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.009 | 0.000 |
| LU | Luxembourg | 0.000 | 0.007 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.007 | – |
| SI | Slovenia | 2.200 | 0.003 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | 0.003 | 0.003 | 0.000 |
| DK | Denmark | 0.000 | – | no reference | – |  | – | – | – | – |
| EE | Estonia | 0.000 | – | no reference | – |  | – | – | – | – |
| NL | Netherlands | 0.000 | – | no reference | – |  | 0.000 | – | – | – |
| XK | Kosovo | – | – | no reference | – |  | – | – | – | 0.000 |

## Licences

`results/hydro_capacities.csv` holds one figure per country, each with its source in `E_store_source`, and can be redistributed under CC BY 4.0 with these sources named. The two datasets among the sources are openly licensed; the other values are single published figures, cited per country.

| Source | Used for | Terms |
|---|---|---|
| [ENTSO-E PECD hydro capacities](https://zenodo.org/records/3985078) (De Felice, 2020) | `data/raw/pecd_storage_GWh.csv`; BA, DE, GR, RS | CC BY 4.0 |
| [Quaranta et al. (2024)](https://doi.org/10.1016/j.est.2024.114431) | `data/manual/quaranta2024_storage.csv`; 10 countries with little reservoir capacity | CC BY 4.0 (open access) |
| [JRC hydro-power-database](https://github.com/energy-modelling-toolkit/hydro-power-database) | `data/raw/jrc-hydro-power-plant-database.csv`; comparison only | CC BY 4.0 |
| [PyPSA-Eur](https://github.com/PyPSA/pypsa-eur) `data/hydro_capacities.csv` | `data/raw/pypsa-eur_hydro_capacities.csv`; the other columns of the result | CC BY 4.0 |
| [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/), 16.1.D | `data/raw/entsoe_stored_energy_weekly.csv`; the highest weekly value of AL, BG, HR, ME, RO, and the stored energy divided by a filling percentage for IT and MK | Released by the TSOs under an [open data licence](https://www.entsoe.eu/news/2019/02/01/tsos-increase-number-of-open-data-available-through-entso-e-s-transparency-platform/) (2019); the licence text was not reachable to confirm the terms |
| National operators, statistics offices, BHA, Terna, ESM, EPCG | `data/manual/national_storage.csv`, `data/manual/storage_choices.csv`; one figure per country | Single published figures, each cited with its document |

## Contents

| Path | What it is |
|---|---|
| `storage_overview.ipynb` | Generates the results: runs `scripts/build_table.py`, then draws the figure and the table (saved with its output) |
| `scripts/build_table.py` | Picks the recommended value per country and writes `results/storage_table.csv` and `results/hydro_capacities.csv`; the rules are at the top of the file |
| `scripts/retrieve.py` | Downloads the raw inputs into `data/raw/` |
| `scripts/national_calculations.py` | Calculates the Spanish (REE) and Italian (Terna + ENTSO-E) storage, which are not published as a capacity, and prints each step |
| `data/raw/jrc-hydro-power-plant-database.csv` | [JRC hydro-power-database](https://github.com/energy-modelling-toolkit/hydro-power-database), commit 3e8a837 |
| `data/raw/pypsa-eur_hydro_capacities.csv` | [PyPSA-Eur](https://github.com/PyPSA/pypsa-eur/blob/109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv), commit 109fec0 |
| `data/raw/pecd_storage_GWh.csv` | [ENTSO-E PECD hydro capacities](https://zenodo.org/records/3985078), summed per country and type |
| `data/raw/entsoe_stored_energy_weekly.csv` | [ENTSO-E Transparency 16.1.D](https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show), weekly stored energy, Dec 2014 to Nov 2026 |
| `data/manual/national_storage.csv` | National and industry figures, each with the link to the document |
| `data/manual/storage_choices.csv` | Two documented choices with source and calculation: IT (ENTSO-E stored energy ÷ Terna filling %) and HR (highest stored) |
| `data/manual/entsoe_peak_overrides.csv` | MK: a reporting error in the ENTSO-E series removed |
| `data/manual/quaranta2024_storage.csv` | [Quaranta et al. 2024](https://doi.org/10.1016/j.est.2024.114431), technical estimate and the ENTSO-E figure they quote |
| `results/storage_table.csv` | All sources and the recommended value per country |
| `results/storage_by_source.png` | The figure above |
| `results/hydro_capacities.csv` | PyPSA-Eur's `data/hydro_capacities.csv` with `E_store[TWh]` updated and a source per country; the capacity columns are unchanged |