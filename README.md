# Financial Data Research Tool

A command-line tool that downloads daily prices for one ticker, measures return and
risk, and saves the results as CSV files, charts and a short report.

It is for learning and research, not for trading decisions.

## Setup

You need macOS or Linux and Python 3.12 or newer. Check with `python3 --version`.
Then, from the project folder:

```sh
python3 -m venv ~/.venvs/fin-research
source ~/.venvs/fin-research/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install -e ".[dev]"
```

The third command installs the exact versions this project was tested with. Activate
the environment again (the second command) in each new terminal.

The environment lives in your home folder because iCloud can damage one that is kept
inside a synced folder such as Documents.

## Use

```sh
fin-research AAPL --start 2020-01-01 --end 2024-12-31
```

| Option | Meaning | Default |
|---|---|---|
| `--start` | First day to include | 5 years before the end |
| `--end` | Last day to include | Yesterday, New York time |
| `--ma` | Up to four moving-average lengths, in trading days | `50 200` |
| `--periods-per-year` | Trading days used to annualize volatility; use 365 for crypto | `252` |
| `--output` | Where to save results | `./output` |
| `--verbose` | Show each step and full error details | Off |

Use Yahoo Finance symbols: `BRK-B` for a share class, `^GSPC` for the S&P 500,
`7203.T` for Tokyo, `BTC-USD` for crypto.

## Results

Each run saves to `output/<TICKER>_<start>_<end>/`. Repeating a run replaces its files.

| File | Contents |
|---|---|
| `report.md` | Results, warnings, charts and definitions. Start here. |
| `summary.csv` | One row of headline results and settings |
| `timeseries.csv` | Daily prices, returns, drawdown and moving averages |
| `price.png`, `drawdown.png`, `returns.png` | Charts |

In the CSV files, returns, volatility and drawdown are fractions: `0.05` means 5%.

The exit code is 0 for success, 1 if the analysis failed and 2 for bad input.

## Definitions

Every metric uses the close adjusted for splits and dividends.

| Metric | Calculation |
|---|---|
| Daily return | Close / previous close - 1 |
| Annualized volatility | Sample standard deviation of daily returns x sqrt(periods per year) |
| Maximum drawdown | Largest fall from a closing high to a later close |
| Moving average | Mean of the latest N closes; blank until N exist |

## Limits

- **Unofficial data.** Prices come from Yahoo Finance through yfinance, which is not
  affiliated with Yahoo and describes the data as intended for personal use. It can
  contain errors, and access can break without notice.
- **Adjusted prices change.** Each new dividend lowers earlier adjusted prices, so they
  differ from the price quoted on the day, and from older downloads.
- **Survivorship bias.** Many delisted companies are missing. Studying only companies
  that still exist makes past results look better than they were.
- **Volatility is approximate.** Annualizing assumes that daily returns are uncorrelated.
- **Positive prices only.** The tool stops if a close is zero or negative, as oil
  futures were on 2020-04-20.

## How it works

```
cli -> validation -> data -> quality -> analysis -> export, plots
                                           |
                                        metrics
```

| Module | Job |
|---|---|
| `cli.py` | Reads options and runs each step in order |
| `validation.py` | Checks input before any download |
| `data.py` | Downloads prices; the only module that uses yfinance |
| `quality.py` | Stops on unusable data and warns about suspicious data |
| `metrics.py` | Calculations only: no network or files |
| `analysis.py` | Collects every result in one object |
| `export.py`, `plots.py` | Write the CSV files, report and charts |
| `errors.py` | Problems that are shown to the user without a traceback |

## Tests

```sh
pytest              # offline
pytest -m network   # contacts Yahoo Finance
```

GitHub Actions runs the offline tests on every push to `main` and every pull request.

## Troubleshooting

| Problem | What to do |
|---|---|
| `command not found: fin-research` | Activate the environment |
| "Yahoo Finance has no data for ..." | Check the symbol on finance.yahoo.com |
| "Yahoo Finance is limiting requests" | Wait a few minutes |
| Anything else | Run again with `--verbose` |
