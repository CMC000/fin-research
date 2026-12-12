"""Smoke test: proves the package is installed and importable."""

import fin_research


def test_package_reports_its_version():
    assert fin_research.__version__ == "0.1.0"
