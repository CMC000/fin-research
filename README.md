# Financial Data Research Tool

Retrieves historical market data for a ticker and calculates return and risk metrics.

**Status:** early development. The command and CSV export work. Charts and the
written report are still to come.

## Setup (macOS, Python 3.12 or newer)

Run these from the project folder:

```sh
python3 -m venv ~/.venvs/fin-research
source ~/.venvs/fin-research/bin/activate
python -m pip install -e ".[dev]"
```

To reproduce the exact tested versions, run
`python -m pip install -r requirements-lock.txt` before the last command.

## Use it

```sh
fin-research AAPL --start 2020-01-01 --end 2024-12-31
```

Results are saved in `output/<TICKER>_<start>_<end>/`. Repeating a run replaces
its files. Run `fin-research --help` to see every option.

## Run the tests

```sh
pytest              # offline
pytest -m network   # contacts Yahoo Finance
```
