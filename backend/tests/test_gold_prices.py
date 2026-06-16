"""Tests for the gold spot provider (yfinance GC=F → ₹/g) + analytics fallback."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.account import Account
from app.models.enums import BrokerType, GoldForm
from app.models.gold import GoldHolding
from app.models.market import FxRate
from app.models.system_setting import SystemSetting
from app.models.user_settings import UserSettings
from app.services.analytics import compute_gold_summary
from app.services.prices.gold import GRAMS_PER_TROY_OZ, fetch_gold_spot


@pytest.mark.asyncio
async def test_fetch_gold_spot_writes_inr_per_gram(session, user) -> None:
    session.add(FxRate(as_of=date(2024, 6, 1), pair="USDINR", rate=Decimal("83")))
    session.commit()

    with patch("app.services.prices.gold._fetch_gc_close", return_value=Decimal("2400")):
        result = await fetch_gold_spot()

    assert result.source == "gold_yf"
    row = session.get(SystemSetting, "gold_spot_inr_per_gram")
    assert row is not None
    expected = (Decimal("2400") * Decimal("83")) / GRAMS_PER_TROY_OZ
    assert Decimal(row.value) == expected.quantize(Decimal("0.01"))


@pytest.mark.asyncio
async def test_fetch_gold_spot_overwrites_existing(session, user) -> None:
    session.add(FxRate(as_of=date(2024, 6, 1), pair="USDINR", rate=Decimal("83")))
    session.add(SystemSetting(key="gold_spot_inr_per_gram", value="1.00"))
    session.commit()

    with patch("app.services.prices.gold._fetch_gc_close", return_value=Decimal("2400")):
        await fetch_gold_spot()

    session.expire_all()
    row = session.get(SystemSetting, "gold_spot_inr_per_gram")
    assert row is not None
    assert Decimal(row.value) > Decimal("1.00")


def test_gold_summary_uses_system_setting_when_no_user_override(session, user) -> None:
    acc = Account(
        user_id=user.id, name="Locker",
        broker_type=BrokerType.PHYSICAL_GOLD,
    )
    session.add(acc)
    session.commit()
    session.add(
        GoldHolding(
            account_id=acc.id,
            form=GoldForm.COIN,
            grams=Decimal("10"),
            purchase_price_inr=Decimal("60000"),
            making_charges_inr=Decimal("0"),
            gst_inr=Decimal("0"),
            purchase_date=date(2024, 1, 1),
            purity=Decimal("0.999"),
        )
    )
    session.add(SystemSetting(key="gold_spot_inr_per_gram", value="7000"))
    session.commit()

    summary = compute_gold_summary(session, user_id=user.id)

    assert summary.spot_per_gram_inr == Decimal("7000")
    assert summary.spot_source == "auto"
    assert summary.value_inr == Decimal("70000")  # 10g * 7000


def test_gold_summary_user_override_beats_auto(session, user) -> None:
    acc = Account(
        user_id=user.id, name="Locker",
        broker_type=BrokerType.PHYSICAL_GOLD,
    )
    session.add(acc)
    session.commit()
    session.add(
        GoldHolding(
            account_id=acc.id,
            form=GoldForm.COIN,
            grams=Decimal("5"),
            purchase_price_inr=Decimal("30000"),
            making_charges_inr=Decimal("0"),
            gst_inr=Decimal("0"),
            purchase_date=date(2024, 1, 1),
            purity=Decimal("0.999"),
        )
    )
    session.add(SystemSetting(key="gold_spot_inr_per_gram", value="7000"))
    session.add(UserSettings(user_id=user.id, gold_price_per_gram_inr=Decimal("7500")))
    session.commit()

    summary = compute_gold_summary(session, user_id=user.id)

    assert summary.spot_per_gram_inr == Decimal("7500")
    assert summary.spot_source == "manual"
    assert summary.value_inr == Decimal("37500")  # 5g * 7500


def test_gold_summary_falls_back_to_cost_when_no_spot(session, user) -> None:
    acc = Account(
        user_id=user.id, name="Locker",
        broker_type=BrokerType.PHYSICAL_GOLD,
    )
    session.add(acc)
    session.commit()
    session.add(
        GoldHolding(
            account_id=acc.id,
            form=GoldForm.COIN,
            grams=Decimal("5"),
            purchase_price_inr=Decimal("30000"),
            making_charges_inr=Decimal("500"),
            gst_inr=Decimal("250"),
            purchase_date=date(2024, 1, 1),
            purity=Decimal("0.999"),
        )
    )
    session.commit()

    summary = compute_gold_summary(session, user_id=user.id)

    assert summary.spot_per_gram_inr is None
    assert summary.spot_source is None
    assert summary.value_inr == Decimal("30750")  # cost basis
