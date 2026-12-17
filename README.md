# Hydro reservoir data for PyPSA-Eur

This repository is split into two parts. Each part delivers the necessary background information to improve the hydro representation within PyPSA-Eur. The two folders are self-contained: own scripts to retrieve the necessary data, the necessary inputs and the resulting files which could be integrated in PyPSA-Eur, all explained in their individual README. Nothing is shared so each part can be reviewed and rerun on its own.

| Part | Question | Result for PyPSA-Eur | PyPSA-Eur file |
|---|---|---|---|
| **1. [Storage capacity](storage_capacity/)** | How much energy can the reservoirs of each country hold (`E_store`, TWh) | [`storage_capacity/results/hydro_capacities.csv`](storage_capacity/results/hydro_capacities.csv) | updates `E_store[TWh]` in `data/hydro_capacities.csv` and adds a source per country ([#1718](https://github.com/PyPSA/pypsa-eur/issues/1718)) |
| **2. [Filling levels](filling_levels/)** | How full are the reservoirs of each country over time (fraction 0–1)? | [`filling_levels/results/hydro_filling_levels.csv`](filling_levels/results/hydro_filling_levels.csv) | new `data/hydro_filling_levels.csv`, read by a proposed new option `solving: options: hydro_reservoir_level` |

Part 1 sets how large the reservoirs are; part 2 sets how full they are at the start and end of an optimisation. Part 2 does not depend on part 1: PyPSA-Eur uses the fraction, which applies to whatever reservoir size the model has. `hydro_reservoir_level` does not exist in PyPSA-Eur yet.

Start with the README in each folder.

## Versions

| Tag | Changes |
|---|---|
| [v1.0](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.0) | First version, referenced in [PyPSA-Eur #1718](https://github.com/PyPSA/pypsa-eur/issues/1718) and [#2489](https://github.com/PyPSA/pypsa-eur/issues/2489). |
| [v1.1](https://github.com/LTBK23/hydro_overview_for_PyPSA-Eur/tree/v1.1) | Part 2: the filling levels of Spain come from Energy-Charts (ENTSO-E) instead of REE, because REE's terms of use do not allow redistribution or commercial use. REE's raw data is no longer included. See [filling_levels/README.md](filling_levels/README.md#spain-ree-replaced-by-energy-charts-v11). Part 1 is unchanged. |
