**Title:** Keep `data/hydro_capacities.csv`, but update `E_store[TWh]` from traceable sources

Related: #1279 (remove the file, on hold) and #1718 (update the file, JRC as candidate source).

## Summary

`data/hydro_capacities.csv` has no traceable source (#1718), and #1279 proposes to remove it and fall back to powerplantmatching / JRC storage values with a quantile fill. We compared the `E_store[TWh]` column country by country against national operators, ENTSO-E and the literature. The result is that the **file is mostly right for the large hydro countries** and the **JRC-based values are far too low**, so removing the file would make things worse. We propose to keep the file (and the `E_store` approach in `build_hydro_profile` / `add_electricity`) but replace the `E_store` column with values that each have a documented source.

## What we did

Reservoir energy storage (TWh per country, reservoir plus mixed/open-loop pumped storage; pure pumped storage excluded because PyPSA-Eur models it as PHS with its own `max_hours`) was collected from:

| Source | What it is | How we use it |
|---|---|---|
| National operators / statistics: NVE (NO), Energiföretagen (SE), REE (ES), RTE (FR), BFE (CH), Energiavirasto (FI), E-Control (AT), REN (PT); British Hydropower Association (GB) | Published reservoir capacity in energy units | Highest trust; used wherever available |
| ENTSO-E PECD hydro capacities ([Zenodo 3985078](https://zenodo.org/records/3985078)) | TSO-reported storage per bidding zone and type (reservoir, open loop, closed loop) | Used where no national figure exists; note it puts open-loop storage in a separate category (e.g. all Norwegian storage is "open loop", reservoir = 0) |
| ENTSO-E Transparency 16.1.D, weekly stored energy (2015–2026) | Filling level in MWh | The highest weekly value is a **lower bound** of the capacity; it replaces a lower value from another source |
| Quaranta et al. ([2024](https://doi.org/10.1016/j.est.2024.114431)) | Technical estimate per country | Used only for small hydro countries; excludes cascades, so a lower bound |
| JRC hydro-power-database | Plant-level `storage_capacity_MWh` of reservoir plants (pumped-storage plants are left out, because the pump capacity is missing for many of them, so mixed and pure plants cannot be told apart) | Shown for comparison; never used where anything else exists |

Decision order per country: national figure → ENTSO-E PECD reservoir (≥ 0.05 TWh) → Quaranta et al. → JRC sum, then raised to the highest ENTSO-E weekly stored energy if that is higher. Two manual choices: IT is derived from ENTSO-E stored energy divided by the filling percentage in the [Terna monthly report](https://www.rinnovabili.it/wp-content/uploads/2026/01/Rapporto_mensile_dicembre_25_8de58e4159b881a.pdf) (34.1 % in December 2025 and 46.0 % in December 2024; no national capacity figure is published), HR uses the highest weekly stored energy (1.40 TWh) instead of PECD (2.05 TWh), a conservative choice that is a lower bound.

## Main findings

- **JRC should not be trusted blindly.** Storage is only filled where the original source reported it. Over the 22 countries with at least 0.05 TWh, the JRC sum of the reservoir plants is 99 TWh against 189 TWh recommended, and 82 TWh of the JRC sum is Norway alone. Without Norway JRC covers about a sixth of the storage: SE 0, FI 0, DE 0, ES 4.1 instead of 18.5, CH 1.8 instead of 8.9. The JRC numbers in #1718 sum all plant types, including pure pumped storage that PyPSA-Eur already models as PHS; for Germany the 0.04 TWh there is entirely pumped storage, because JRC has no storage value for the three German reservoir plants. powerplantmatching inherits this for hydro storage. Filling the gaps with a duration quantile (#1279) would replace a known-good figure with a guess for exactly the countries that matter most.
- **The current file is close for the large hydro countries.** NO, SE, ES, CH, FI and AT are within ±6 % of the national figures.
- **Clear overestimates:** FR 9.8 → 3.6 TWh (RTE hydraulic stock; PECD gives 10 TWh, which we think counts something else, since the ENTSO-E filling peak is 3.2), RO 12.1 → 2.85, BG 4.0 → 2.24, HR 2.8 → 1.40, BA 2.5 → 1.67, and the small countries CZ 1.5, PL 1.6, SK 2.2, SI 2.2, LV 1.8 TWh, where every independent source is at or below about 0.2 TWh.
- **Underestimates or gaps:** GR 2.3 → 3.5, PT 2.6 → 3.27, and GB, RS (0 in the file), AL, ME, MK (missing). IT goes from 7.9 to 6.5 and DE from 0.3 to 0.26 TWh.
- **The 0.2 TWh minimum is too high for countries with little reservoir capacity.** PyPSA-Eur does not use `E_store` as it is: `add_electricity.py` does `hydro_stats["E_store[TWh]"].clip(lower=0.2)`, which replaces every value below 0.2 TWh, including 0, with 0.2 TWh. So every country gets at least 0.2 TWh of reservoir storage. Nine countries have a recommended value below that: SI 0.003, LU 0.007, HU 0.009, BE 0.013, IE 0.013, LT 0.019, LV 0.038, SK 0.046 and PL 0.065 TWh. The minimum gives them 3 to 67 times the recommended storage. For SI, SK, PL and LV the file is above 0.2 TWh today, so after the update the minimum would undo most of the correction. PyPSA-Eur then divides this storage by the country's reservoir turbine capacity to get `max_hours`, so with little capacity 0.2 TWh becomes an implausibly long duration: with the reservoir capacity in the JRC data, about 330 hours at full output in SI (recommended: 5 h) and about 7,100 hours in HU (recommended: 320 h).
- In total, the countries with a value in both go from 201 to 184 TWh; most of the change is FR and RO.

## Caveats

- PECD reservoir values exclude open-loop pumped storage; for countries with large mixed plants (AT, PT, ES) this makes PECD a lower bound.
- The ENTSO-E stored energy appears to include the upper reservoirs of mixed pumped storage, and reporting is not consistent (MK reports 2.11 TWh in the week ending 24 Aug 2024 against about 0.2 TWh in the weeks around it; we treat it as an error and use 0.47 TWh).
- National figures differ in definition (usable vs. total, energy equivalent at average head). We took the figure the operator publishes and linked the document.
- Germany: ENTSO-E has no stored-energy series for DE or DE_LU (DE_AT_LU before Oct 2018 also contains Austria). Energy-Charts shows a daily German series from EEX with a peak of 0.635 TWh, but it is not clear what it includes (e.g. upper basins of pumped storage, which PyPSA-Eur already models as PHS), so we use PECD (0.26 TWh).

## Question: the other columns of the file

We only changed `E_store[TWh]`. The other three columns are used partly or not at all, and we would like to know what they are meant to be:

| Column | Read by PyPSA-Eur? | What it seems to contain |
|---|---|---|
| `p_nom_discharge[GW]` | Only with `hydro_max_hours: estimate_by_large_installations`, which sets `max_hours = E_store / p_nom_discharge`. The default `energy_capacity_totals_by_country` does not read it. | The whole hydro fleet: run-of-river, reservoir and pumped storage (see below) |
| `p_nom_store[GW]` | No | Probably the pump capacity, but it does not match JRC everywhere: FR 6.99 GW is above the 5.75 GW of pumped-storage turbines in JRC, while ES 2.75 GW and PT 1.03 GW are far below the JRC pump capacity (at least 4.83 and 2.22 GW; JRC lacks pump values for some plants) |
| `InflowHourlyAvg[GWh]` | No | Average hourly inflow; the model computes the inflow in `build_hydro_profile` instead |

**Why does `p_nom_discharge` include run-of-river?** Compared with the JRC hydro-power-database, it follows the total including run-of-river (correlation 0.98) more closely than the total without it (0.95). Examples: FR 25.4 GW against 20.6 GW in JRC including run-of-river and 14.4 GW without; AT 13.1 against 13.5 and 8.8; FI 3.2 against 2.6 and 1.3; SE 16.4 against 13.7 and 11.7. BE, LU, IE and LT have almost only pure pumped storage, and their values are about that plus run-of-river. With `estimate_by_large_installations` this makes `max_hours` too low, because the divisor includes run-of-river and pure pumped storage, which have their own components in PyPSA-Eur.

Questions:
- Is it intended that `p_nom_discharge` includes run-of-river and pure pumped storage? Should it be reservoir plus mixed pumped storage only, or be dropped?
- Are `p_nom_store` and `InflowHourlyAvg` still needed, given that nothing reads them?

We leave these columns unchanged here; see [Outlook](#outlook).

## Data not plotted

The comparison figure shows seven series: current file, recommended, national, PECD reservoir, ENTSO-E highest stored, Quaranta technical and JRC. Left out because they duplicate or are not comparable: powerplantmatching (same JRC/GEM storage), JRC/ppm pure pumped storage (not part of `E_store`), ENTSO-E ERAA (overlaps PECD), the "ENTSO-E reported" column of Quaranta et al. (equals the stored-energy peak), and a volume × head estimate from GloHydroRes. All countries are plotted, including those below the 0.2 TWh minimum (grey band), except DK, EE, NL and XK, where no source has a value above zero.

## Reproducibility

Scripts, inputs with links, the table and the notebook are in <link to repository / gist>. `python scripts/retrieve.py` downloads JRC, the PyPSA-Eur file and PECD; `--entsoe` also downloads the ENTSO-E filling levels with an API token. `scripts/build_table.py` applies the rules above, writes the table and the updated `results/hydro_capacities.csv`, and the notebook draws the figure and the table.

## Proposal

1. Replace `E_store[TWh]` in `data/hydro_capacities.csv` with the recommended values and add a `source` column (or a header comment) with the link per country or a link to this small repository. A ready file is in `results/hydro_capacities.csv`: `E_store[TWh]` updated, a column `E_store_source` with the link per country, AL, ME and MK added, and the other columns unchanged.
2. Lower or remove the 0.2 TWh minimum (`clip(lower=0.2)`) in `add_electricity.py`, so that countries with little reservoir capacity keep their documented value.
3. Close #1279 in favour of this and close #1718 with the update.
4. Leave the capacity columns unchanged for now (see [the questions above](#question-the-other-columns-of-the-file) and the [Outlook](#outlook)).

## Outlook

The capacities will be corrected in powerplantmatching: we will propose changes there that fix the hydro capacities and the JRC-based storage values (<link to powerplantmatching issue / PR>). Once those are in, the capacity columns of `data/hydro_capacities.csv` can be revisited, or taken from powerplantmatching directly.
