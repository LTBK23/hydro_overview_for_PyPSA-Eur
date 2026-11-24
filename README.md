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
| `data/manual/entsoe_peak_overrides.csv` | MK (reporting error removed) and DE (no regular weekly series) |
| `data/manual/quaranta2024_storage.csv` | [Quaranta et al. 2024](https://doi.org/10.1016/j.est.2024.114431), technical estimate and the ENTSO-E figure they quote |
| `results/hydro_capacities.csv` | PyPSA-Eur's `data/hydro_capacities.csv` with `E_store[TWh]` updated and a source per country; the capacity columns are unchanged |
| `ISSUE.md` | Text for the PyPSA-Eur issue |

## Notes

- Pure pumped storage is left out of every source, because PyPSA-Eur models it as PHS with its own `max_hours`. In the JRC data a pumped plant counts as pure when its pump capacity is at least 90 % of its turbine capacity.
- PyPSA-Eur raises every `E_store` below 0.2 TWh to 0.2 TWh (`clip(lower=0.2)` in `add_electricity.py`). The notebook explains this and shows what it does to the small countries.
- The highest ENTSO-E stored energy is a lower bound; Quaranta et al. exclude cascades, so their estimate is also a lower bound.
- The PECD download (Zenodo) and the ENTSO-E download (token) need to be rerun
