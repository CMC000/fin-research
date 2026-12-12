# Financial Data Research Tool

Retrieves historical market data for a ticker and calculates return and risk metrics.

**Status:** early development. Only the project skeleton exists so far.

## Setup (macOS, Python 3.12 or newer)

Run these from the project folder:

```sh
python3 -m venv ~/.venvs/fin-research
source ~/.venvs/fin-research/bin/activate
python -m pip install -e ".[dev]"
```

To reproduce the exact tested versions, run
`python -m pip install -r requirements-lock.txt` before the last command.

## Run the tests

```sh
pytest
```
