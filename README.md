# Hydro reservoir data for PyPSA-Eur

This repository is split into two parts. Each part delivers the necessary background information to improve the hydro representation within PyPSA-Eur. The two folders are self-contained: own scripts to retrieve the necessary data, the necessary inputs and the resulting files which could be integrated in PyPSA-Eur, all explained in their individual README. Nothing is shared so each part can be reviewed and rerun on its own.

| Part | Question | Result for PyPSA-Eur | PyPSA-Eur file |
|---|---|---|---|
| **1. [Storage capacity](storage_capacity/)** | How much energy can the reservoirs of each country hold (`E_store`, TWh) | [`storage_capacity/results/hydro_capacities.csv`](storage_capacity/results/hydro_capacities.csv) | replaces `data/hydro_capacities.csv`: new `E_store[TWh]` with a source per country, retrieved by PyPSA-Eur as the dataset `hydro_capacities` ([#1718](https://github.com/PyPSA/pypsa-eur/issues/1718)) |
| **2. [Filling levels](filling_levels/)** | How full are the reservoirs of each country over time (fraction 0–1)? | [`filling_levels/results/hydro_filling_levels.csv`](filling_levels/results/hydro_filling_levels.csv) | new `data/hydro_filling_levels.csv`, read by a proposed new option `solving: options: hydro_reservoir_level` |

Part 1 sets how large the reservoirs are; part 2 sets how full they are at the start and end of an optimisation. Part 2 does not depend on part 1: PyPSA-Eur uses the fraction, which applies to whatever reservoir size the model has. `hydro_reservoir_level` does not exist in PyPSA-Eur yet.

Start with the README in each folder.

## Versions

| Tag | Changes |
|---|---|
| [v1.0](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.0) | First version, referenced in [PyPSA-Eur #1718](https://github.com/PyPSA/pypsa-eur/issues/1718) and [#2489](https://github.com/PyPSA/pypsa-eur/issues/2489). |
| [v1.1](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.1) | Part 2: the filling levels of Spain come from Energy-Charts (ENTSO-E) instead of REE, because REE's terms of use do not allow redistribution or commercial use. REE's raw data is no longer included. See [filling_levels/README.md](filling_levels/README.md#spain-ree-replaced-by-energy-charts-v11). Part 1 is unchanged. |
| [v1.2](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.2) | Part 1: PyPSA-Eur downloads `results/hydro_capacities.csv` from this tag as the dataset `hydro_capacities`. The Italian source text no longer refers to a file of this repository, and the header names v1.2. Both parts: the Terna report is linked on terna.it instead of a copy on rinnovabili.it; licences added (see below). No values change. |
| [v1.3](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.3) | Part 1: Montenegro and North Macedonia no longer use ENTSO-E PECD, which is 3.5 and 2.5 times the highest stored energy they ever reported to ENTSO-E. ME: highest weekly stored energy, 0.505 TWh instead of 1.778, as for Croatia; EPCG's figures for Piva (275 GWh) and Perućica support it. MK: ENTSO-E stored energy ÷ ESM's filling percentage, 0.594 TWh instead of 1.188, as for Italy. No other values change. Part 2 is unchanged. |
| [v1.4](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.4) | Both parts: code cleanup in the style of PyPSA-Eur (ruff, shorter docstrings, no duplicated functions, simpler ENTSO-E download without cache and retries). The ENTSO-E token is now read only from the environment variable `ENTSOE_API_KEY`. No values change; the header of `storage_capacity/results/hydro_capacities.csv` names v1.4. |

## Licences

- **Code** (`scripts/`, the notebook): MIT, see [LICENSE](LICENSE).
- **Results** (`results/` of both parts): CC BY 4.0, with the sources named in each file and in the README of each part. `storage_capacity/results/hydro_capacities.csv` holds one published figure per country, each with its source; the licences of the sources are in [storage_capacity/README.md](storage_capacity/README.md#licences). For `filling_levels/results/hydro_filling_levels.csv`, see [filling_levels/README.md](filling_levels/README.md#licences).
- **Input copies** (`data/raw/`, `data/manual/`): each file keeps the terms of its source, listed in the README of each part. They are included so that the results can be rebuilt without downloading; `scripts/retrieve.py` of each part downloads them again.
