"""Errors the application expects and can explain to the user.

Catching FinResearchError catches all of them. Any other exception is a bug in
our code, and should show a full traceback instead of a friendly message.
"""


class FinResearchError(Exception):
    """Base class for every expected error."""


class InvalidInputError(FinResearchError):
    """The user supplied a ticker, date or setting that cannot be used."""


class DataSourceError(FinResearchError):
    """The data provider could not be reached or sent an unusable response."""


class TickerNotFoundError(DataSourceError):
    """The data provider does not recognise the ticker."""


class NoDataError(DataSourceError):
    """The provider returned no prices for the requested dates."""


class RateLimitError(DataSourceError):
    """The provider is refusing requests because too many were made."""


class DataQualityError(FinResearchError):
    """The downloaded prices cannot give meaningful results."""


class ExportError(FinResearchError):
    """The results could not be written to disk."""
