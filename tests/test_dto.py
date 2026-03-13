from datetime import date

import pytest

from app.core.dto import EventDto


@pytest.mark.parametrize(
    "raw_symbol,expected",
    [
        ("aapl", "AAPL"),
        (" MSFT ", "MSFT"),
        (" gOoGl ", "GOOGL"),
        ("TSLA", "TSLA"),
    ],
)
def test_symbol_normalised(raw_symbol, expected):
    e = EventDto(symbol=raw_symbol, event_type="earnings", event_date=date(2026, 4, 1), title="t")
    assert e.symbol == expected


@pytest.mark.parametrize(
    "raw_type,expected",
    [
        ("Earnings", "earnings"),
        (" DIVIDEND ", "dividend"),
        ("Split", "split"),
        ("economic", "economic"),
    ],
)
def test_event_type_normalised(raw_type, expected):
    e = EventDto(symbol="AAPL", event_type=raw_type, event_date=date(2026, 4, 1), title="t")
    assert e.event_type == expected


def test_details_defaults_to_empty_dict():
    e = EventDto(symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="t")
    assert e.details == {}


def test_details_accepts_arbitrary_nested_data():
    e = EventDto(
        symbol="AAPL",
        event_type="earnings",
        event_date=date(2026, 4, 1),
        title="t",
        details={"eps": 1.5, "meta": {"source": "pa"}},
    )
    assert e.details["eps"] == 1.5
    assert e.details["meta"]["source"] == "pa"


def test_normalisation_produces_stable_dedup_key():
    """Mixed-case inputs must yield the same (symbol, event_type) dedup key."""
    a = EventDto(symbol=" aapl ", event_type=" Earnings ", event_date=date(2026, 4, 1), title="t")
    b = EventDto(symbol="AAPL", event_type="earnings", event_date=date(2026, 4, 1), title="t")
    assert (a.symbol, a.event_type) == (b.symbol, b.event_type)
