"""Pydantic schemas for physical gold holdings."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import GoldForm


class GoldHoldingBase(BaseModel):
    account_id: int
    form: GoldForm
    grams: Decimal = Field(gt=0)
    purity: Decimal = Field(default=Decimal("0.9999"), gt=0, le=1)
    purchase_date: date
    purchase_price_inr: Decimal = Field(gt=0)
    making_charges_inr: Decimal = Field(default=Decimal(0), ge=0)
    gst_inr: Decimal = Field(default=Decimal(0), ge=0)
    notes: str | None = Field(default=None, max_length=500)


class GoldHoldingCreate(GoldHoldingBase):
    pass


class GoldHoldingUpdate(BaseModel):
    grams: Decimal | None = Field(default=None, gt=0)
    purity: Decimal | None = Field(default=None, gt=0, le=1)
    purchase_price_inr: Decimal | None = Field(default=None, gt=0)
    making_charges_inr: Decimal | None = Field(default=None, ge=0)
    gst_inr: Decimal | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class GoldHoldingRead(GoldHoldingBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
