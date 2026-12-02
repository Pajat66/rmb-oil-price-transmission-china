# Renminbi-denominated oil prices and inflation in China

Replication files for *Renminbi-denominated oil-price movements and inflation dynamics across China's price system*. The study estimates how measured RMB oil-cost changes are associated with changes in fuel-and-power purchase-price, producer-price, and consumer-price inflation. A customs analysis relates the oil benchmark to crude-oil import unit values and those unit values to domestic prices.

## Data and transformations

The macroeconomic calendar spans January 1998 through October 2026 (346 months), and the customs calendar spans January 2015 through October 2026 (142 months). Equation-specific samples account for publication gaps, first differences, lags, and horizon truncation. The three main outcomes are estimated separately at horizons 0–12, for 39 primary local projections.

- [Source manifest](data/manifests/sources_202610.csv) identifies the 19 historical and October-vintage inputs, original filenames, units, source links, archive checksums and provider terms. [Source retrieval and treatment](docs/source_data.md) describes the historical splice and source-specific constraints.
- [Variable dictionary](data/metadata/variable_dictionary.csv), [coverage](data/metadata/variable_coverage.csv), and [model inputs](data/model_inputs/2026-10) document the monthly series. RMB Brent is USD Brent times the CNY-per-USD rate. The oil exposure is 100 times the monthly log difference. The inflation outcomes are monthly changes in year-on-year rates in percentage points. Import unit value divides HS27090000 import value in CNY by import quantity in kg.
- [Result index](results/index_202610.json) locates the estimations, numerical results and checks. [Exhibit index](docs/exhibits.csv) uses the final independent numbering for the main figures and tables, supplementary materials and Data S1.

## Software and estimation

Use Python 3.12 with the pinned dependencies. From the repository root:

    python -m venv .venv
    # Activate .venv (Scripts/Activate.ps1 on PowerShell, bin/activate on POSIX).
    python -m pip install -r requirements.txt
    python -m pip check
    python scripts/reproduce_202610.py --output run/core --core
    python scripts/reproduce_validation.py run/core run/validation
    python scripts/reproduce_extensions.py run/core config/extensions_202610.json config/extensions_202610.sha256 run/extensions
    python scripts/verify_release.py run/core run/validation run/extensions --receipt run/numerical_check.csv

The output directories must be new. The first command that runs the analysis rebuilds six matrices from the archived data, then estimates the primary regressions and customs links. Omit the core flag to rebuild the matrices only. The validation and extensions commands use those matrices to re-estimate the registered checks, extreme-period exclusions, directional specifications, and influence-month comparisons.

Primary LP inference uses Bartlett HAC with bandwidth max(12, h + 1), finite-sample correction, and 5,000 noncircular moving-block bootstrap draws. The primary block length is 12 months, with 6 and 18 as sensitivity checks. The random seed is 20261004 for the primary moving-block bootstrap. Paired comparisons use common origin resamples. Benjamini–Hochberg and Holm decisions are reported separately for the registered test families. Link 1 uses a distributed-lag regression and a full HAC covariance for lag sums. Formal stability tests use the dependent-wild-bootstrap specifications in config.

## Figures and tables

    python scripts/reproduce_figures.py --output run/figures
    python scripts/reproduce_tables.py --output run/tables

- Figures 2–14 render from exact deposited plotting inputs in figures/data, including the empirical support and the bootstrap draws used for plotted densities. The plot scripts preserve the approved layouts. The supplementary figure renderer reads the sealed stability output files and matches the rolling and recursive series to the main plot inputs. For a raster match to the deposited assets, install Arial. The software can use the fallback fonts supported by the plotting style where allowed.
- Figure 1 is an author-provided Canva-based workflow. The original Canva PDF export is in figures/source and the approved final vector PDF and raster output are in figures. The final export contains localized labels for the units and Link 2. The reproduction command copies this approved asset.
- The six main tables, Supplementary Tables S1–S21, and Data S1 are available as editable workbooks in tables and supplementary. The table command reconstructs their typed worksheet cells and verifies each cell against the deposited files. Use the deposited workbooks for the original formatting and Excel number formats. The statistical commands above re-estimate the numerical source results.

## Citation and licenses

Cite the authors and this version of the research software and data using [CITATION.cff](CITATION.cff) and the versioned record linked from the [GitHub release](https://github.com/Pajat66/rmb-oil-price-transmission-china/releases/tag/v3.1.0). The versions belong to [Zenodo concept DOI 10.5281/zenodo.20714251](https://doi.org/10.5281/zenodo.20714251).

The [license scopes](licenses/scopes.json) apply MIT to author software and CC BY 4.0 to author-generated statistical results. Third-party observations and derived observation tables retain applicable provider terms. The source manifest identifies attribution and applicable terms for each input.

