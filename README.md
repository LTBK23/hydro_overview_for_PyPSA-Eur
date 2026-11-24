# Hydro reservoir storage (E_store) for PyPSA-Eur

Reservoir energy storage per country from national operators, ENTSO-E, Quaranta et al. (2024) and the JRC hydro-power-database, compared with `E_store[TWh]` in PyPSA-Eur's `data/hydro_capacities.csv`.

## Run

```bash
pip install -r requirements.txt
python scripts/retrieve.py            # optional: re-download JRC, the PyPSA-Eur file and ENTSO-E PECD
python scripts/retrieve.py --entsoe   # optional: also the ENTSO-E stored energy (token needed, see below)
jupyter nbconvert --to notebook --execute --inplace storage_overview.ipynb
```

**ENTSO-E token:** create a file `.env` in this folder (next to this README) with the line `ENTSOE_API_KEY=your-token`, or set the environment variable `ENTSOE_API_KEY`. `.env` is listed in `.gitignore`. A token can be requested from the ENTSO-E Transparency Platform (register, then email transparency@entsoe.eu with "RESTful API access" in the subject).

**Dry run without touching the shipped data:** `python scripts/retrieve.py --entsoe --out-dir dryrun` writes to `dryrun/` instead of `data/raw/`, so the downloads can be compared with the shipped copies first.

**Downloads that are already there:** the JRC, PyPSA-Eur and PECD files are skipped if they exist. The ENTSO-E series is downloaded one year at a time and each year is kept in `cache/entsoe/` (git-ignored). Past years come from the cache, the current year is always downloaded again. If ENTSO-E fails for an area, the script says so (it does not report "no data") and a second run continues from the cache. `--refresh` downloads everything again. What ENTSO-E answered for each country and bidding zone is written to `entsoe_stored_energy_status.csv`.

All inputs are already in `data/`, so the notebook runs without downloading anything. It calls `scripts/build_table.py`, which writes `results/storage_table.csv` and `results/hydro_capacities.csv`, then draws `results/storage_by_source.png` and the table.

## Contents

| Path | What it is |
|---|---|
| `storage_overview.ipynb` | Figure and table (executed) |
| `scripts/retrieve.py` | Downloads the raw inputs |
| `scripts/build_table.py` | Picks the recommended value per country; the rules are at the top of the file |
| `data/raw/jrc-hydro-power-plant-database.csv` | [JRC hydro-power-database](https://github.com/energy-modelling-toolkit/hydro-power-database), commit 3e8a837 |
| `data/raw/pypsa-eur_hydro_capacities.csv` | [PyPSA-Eur](https://github.com/PyPSA/pypsa-eur/blob/109fec071706d18dae71c26484ad27c3a1c654e3/data/hydro_capacities.csv), commit 109fec0 |
| `data/raw/pecd_storage_GWh.csv` | [ENTSO-E PECD hydro capacities](https://zenodo.org/records/3985078), summed per country and type |
| `data/raw/entsoe_stored_energy_weekly.csv` | [ENTSO-E Transparency 16.1.D](https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show), weekly stored energy, Dec 2014 to Nov 2026 |
| `data/manual/national_storage.csv` | National and industry figures, each with the link to the document |
| `data/manual/storage_choices.csv` | Two documented choices: IT (ENTSO-E stored energy ÷ Terna filling %) and HR (highest stored) |
| `data/manual/entsoe_peak_overrides.csv` | MK: a reporting error in the ENTSO-E series removed |
| `data/manual/quaranta2024_storage.csv` | [Quaranta et al. 2024](https://doi.org/10.1016/j.est.2024.114431), technical estimate and the ENTSO-E figure they quote |
| `results/hydro_capacities.csv` | PyPSA-Eur's `data/hydro_capacities.csv` with `E_store[TWh]` updated and a source per country; the capacity columns are unchanged |
| `ISSUE.md` | Text for the PyPSA-Eur issue |

## Notes

- Pure pumped storage is left out of every source, because PyPSA-Eur models it as PHS with its own `max_hours`. From the JRC data only the reservoir plants are used: all pumped-storage plants are left out, because the pump capacity is missing for many of them, so mixed and pure plants cannot be told apart.
- PyPSA-Eur raises every `E_store` below 0.2 TWh to 0.2 TWh (`clip(lower=0.2)` in `add_electricity.py`). The notebook explains this and shows what it does to the small countries.
- The highest ENTSO-E stored energy is a lower bound; Quaranta et al. exclude cascades, so their estimate is also a lower bound.
- The PECD download (Zenodo) and the ENTSO-E download (token) need to be rerun

## Result

![Hydro reservoir storage per country by source](results/storage_by_source.png)

One row per country, sorted by the recommended value (orange cross), on a logarithmic axis. PyPSA-Eur raises every `E_store` below 0.2 TWh to 0.2 TWh (`E_store[TWh].clip(lower=0.2)` in `add_electricity.py`); the grey band marks that range. DK, EE, NL and XK are not plotted, because no source has a value above zero for them.

All values in TWh, except the capacity in GW. Links go to the source document; the full table is in [the notebook](storage_overview.ipynb) and in [`results/storage_table.csv`](results/storage_table.csv).

* **JRC reservoir GW:** turbine capacity of the same JRC plants as the JRC storage sum (reservoir plants).

| Code | Country | PyPSA-Eur file | Recommended | Basis | National | National source | ENTSO-E PECD | ENTSO-E highest stored | Quaranta technical | JRC plants | JRC reservoir GW |
|---|---|--:|--:|---|--:|---|--:|--:|--:|--:|--:|
| NO | Norway | 84.400 | 87.438 | national operator | 87.438 | [NVE reservoir statistics](<https://www.nve.no/energi/analyser-og-statistikk/magasinstatistikk/>) | 0.000 | 83.251 | – | 82.266 | 31.609 |
| SE | Sweden | 33.800 | 33.700 | national operator | 33.700 | [Energiföretagen weekly reservoir report](<https://www.energiforetagen.se/4a5642/globalassets/energiforetagen/statistik/kraftlaget/aktuellt-magasinslage-sverige-veckorapport.pdf>) | 33.247 | 30.694 | 4.968 | 0.000 | 11.646 |
| ES | Spain | 18.400 | 18.526 | national operator | 18.526 | [REE hydroelectric reserves (annual + hyperannual reservoirs)](<https://apidatos.ree.es/en/datos/generacion/reservas-hidroelectricas?start_date=2025-01-01T00:00&end_date=2025-12-31T23:59&time_trunc=month>) | 11.840 | 15.495 | 9.932 | 4.098 | 8.369 |
| CH | Switzerland | 8.400 | 8.895 | national operator | 8.895 | [BFE weekly report on reservoir content](<https://pubdb.bfe.admin.ch/de/publication/download/12445>) | 8.155 | 7.600 | – | 1.803 | 9.518 |
| IT | Italy | 7.900 | 6.526 | national share | – |  | 5.649 | 4.409 | 2.077 | 3.092 | 6.565 |
| FI | Finland | 5.500 | 5.500 | national operator | 5.500 | [Energiavirasto, Sähkön toimitusvarmuus vuonna 2024, p. 7](<https://energiavirasto.fi/documents/11120570/199565096/S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf/8055dc33-bda9-6fef-9210-779360d409f3/S%C3%A4hk%C3%B6n+toimitusvarmuus+vuonna+2024.pdf>) | 5.530 | 4.512 | 0.689 | 0.000 | 1.345 |
| FR | France | 9.800 | 3.591 | national operator | 3.591 | [RTE hydraulic stock](<https://www.services-rte.com/en/view-data-published-by-rte/hydraulic-stock.html>) | 10.000 | 3.179 | 2.410 | 2.126 | 8.635 |
| GR | Greece | 2.300 | 3.500 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 3.500 | 3.060 | 0.639 | 1.855 | 2.586 |
| PT | Portugal | 2.600 | 3.267 | national operator | 3.267 | [REN weekly information on the electricity system](<https://datahub.ren.pt/media/bksou55z/ren-informação-semanal-do-sistema-eletroprodutor_2026_03.pdf>) | 1.187 | 3.116 | 0.437 | 1.097 | 1.604 |
| AT | Austria | 3.200 | 3.266 | national operator | 3.266 | [E-Control, Statistikbroschüre 2025, p. 10](<https://www.e-control.at/documents/1785851/1811582/E-Control-Statistikbroschuere-2025-barrierefrei.pdf>) | 0.762 | 2.001 | 0.552 | 1.545 | 4.960 |
| RO | Romania | 12.100 | 2.850 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 2.142 | 2.850 | 1.019 | 0.000 | 5.303 |
| BG | Bulgaria | 4.000 | 2.241 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 0.843 | 2.241 | 1.177 | 0.000 | 1.500 |
| ME | Montenegro | – | 1.778 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 1.778 | 0.505 | – | 0.003 | 0.363 |
| BA | Bosnia and Herzegovina | 2.500 | 1.669 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 1.669 | – | – | 0.000 | 1.570 |
| AL | Albania | – | 1.522 | [highest stored (above ENTSO-E PECD)](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 1.450 | 1.522 | – | 0.062 | 1.676 |
| HR | Croatia | 2.800 | 1.404 | [highest stored](<https://transparency.entsoe.eu/generation/r2/waterReservoirsAndHydroStoragePlants/show>) | – |  | 2.046 | 1.404 | 0.551 | 0.000 | 1.328 |
| MK | North Macedonia | – | 1.188 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 1.188 | 0.470 | – | 0.000 | 0.533 |
| GB | United Kingdom | 0.000 | 0.900 | industry association | 0.900 | [British Hydropower Association manifesto 2024](<https://british-hydro.org/wp-content/uploads/2024/01/BHA-Manifesto-1.pdf>) | 0.000 | – | – | 0.000 | 0.524 |
| RS | Serbia | 0.000 | 0.646 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 0.646 | 0.651 | – | 0.646 | 1.875 |
| DE | Germany | 0.300 | 0.258 | [ENTSO-E PECD](<https://zenodo.org/records/3985078>) | – |  | 0.258 | – | 0.081 | 0.000 | 0.190 |
| CZ | Czechia | 1.500 | 0.202 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.002 | – | 0.202 | 0.000 | 0.711 |
| PL | Poland | 1.600 | 0.065 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.001 | – | 0.065 | 0.001 | 0.413 |
| SK | Slovakia | 2.200 | 0.046 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.046 | 0.000 | 0.804 |
| LV | Latvia | 1.800 | 0.038 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.016 | 0.011 | 0.038 | 0.046 | 0.884 |
| LT | Lithuania | 0.200 | 0.019 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | 0.012 | 0.019 | 0.000 | 0.101 |
| BE | Belgium | 0.000 | 0.013 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.013 | 0.000 | 0.013 |
| IE | Ireland | 0.000 | 0.013 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.013 | 0.000 | 0.001 |
| HU | Hungary | 0.100 | 0.009 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.009 | 0.000 | 0.028 |
| LU | Luxembourg | 0.000 | 0.007 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | – | 0.007 | – | – |
| SI | Slovenia | 2.200 | 0.003 | [Quaranta et al. technical](<https://doi.org/10.1016/j.est.2024.114431>) | – |  | 0.000 | 0.003 | 0.003 | 0.000 | 0.602 |
| DK | Denmark | 0.000 | – | no reference | – |  | – | – | – | – | – |
| EE | Estonia | 0.000 | – | no reference | – |  | – | – | – | – | – |
| NL | Netherlands | 0.000 | – | no reference | – |  | 0.000 | – | – | – | – |
| XK | Kosovo | – | – | no reference | – |  | – | – | – | 0.000 | 0.035 |
