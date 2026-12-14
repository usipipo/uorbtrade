"""Tests for Telegram notification cards (images + formatted text)."""

import os
import tempfile

import pytest

from orb_bot.bot.telegram_images import make_entry_card, make_exit_card
from orb_bot.bot.telegram_bot import (
    _wallet_suffix,
    format_entry_text,
    format_exit_text,
)


def _is_png(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(8) == b"\x89PNG\r\n\x1a\n"


def test_wallet_suffix_shows_only_last_five_chars():
    assert _wallet_suffix("0x1234567890abcdef1234567890abcdef") == "bcdef"
    assert _wallet_suffix("abcde") == "abcde"
    assert _wallet_suffix("ab") == "ab"
    assert _wallet_suffix(None) == "?????"
    assert _wallet_suffix("") == "?????"


def test_entry_card_generates_valid_png(tmp_path):
    out = tmp_path / "entry.png"
    make_entry_card(
        symbol="BTC/USDC:USDC", side="long", entry=101.20, stop=99.70,
        target=102.70, size_btc=60.952, wallet_address="0xdeadbeef1234567890abcdef",
        output_path=str(out),
    )
    assert out.exists()
    assert _is_png(str(out))


def test_exit_card_generates_valid_png(tmp_path):
    out = tmp_path / "exit.png"
    make_exit_card(
        symbol="BTC/USDC:USDC", side="long", entry=101.20, exit_price=99.20,
        pnl_usdc=-121.90, pnl_pct=-2.00, reason="stop", size_btc=60.952,
        duration_min=15, wallet_address="0xdeadbeef1234567890abcdef",
        output_path=str(out),
    )
    assert out.exists()
    assert _is_png(str(out))


def test_format_entry_text_contains_freqtrade_fields():
    text = format_entry_text(
        pair="BTC/USDC:USDC", side="long", entry=101.20, stop=99.70,
        target=102.70, size_btc=60.952, leverage=10.0,
        wallet_suffix="bcdef", timestamp="2025-01-06 14:30:00 UTC",
    )
    for token in [
        "UORBTRADE ENTRY", "BTC/USDC:USDC", "LONG", "Direction: LONG (10x)",
        "$101.20", "$99.70", "$102.70", "60.952 BTC", "****bcdef",
    ]:
        assert token in text, f"missing {token!r} in entry text"


def test_format_exit_text_contains_freqtrade_fields():
    text = format_exit_text(
        pair="BTC/USDC:USDC", side="long", entry=101.20, exit_price=99.20,
        pnl_usdc=-121.90, pnl_pct=-2.00, reason="stop", size_btc=60.952,
        duration_min=15, wallet_suffix="bcdef", timestamp="2025-01-06 14:45:00 UTC",
    )
    for token in [
        "UORBTRADE EXIT", "BTC/USDC:USDC", "LONG", "Exit Reason:", "STOP", "🛑",
        "$101.20", "$99.20", "$-121.90", "-2.00%", "15 min", "60.952 BTC", "****bcdef",
    ]:
        assert token in text, f"missing {token!r} in exit text"
