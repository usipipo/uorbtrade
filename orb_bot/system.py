"""
System utilities for uorbtrade.
"""

import asyncio
import sys


def asyncio_setup() -> None:
    """Setup asyncio event loop policy."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def print_version_info() -> None:
    """Print version information."""
    from orb_bot import __version__
    print(f"uorbtrade {__version__}")