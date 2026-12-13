"""
Custom exceptions for uorbtrade.
"""


class UorbtradeException(Exception):
    """Base exception for uorbtrade."""
    pass


class ConfigurationError(UorbtradeException):
    """Raised when configuration is invalid."""
    pass


class OperationalException(UorbtradeException):
    """Raised for operational errors."""
    pass