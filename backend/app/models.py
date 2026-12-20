from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HitlFeedbackRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=12)
    quote_id: str = Field(..., min_length=2, max_length=32)
    action: Literal["approve", "override"]
    analyst_note: str = Field(default="", max_length=240)


class TranscriptQARequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=12)
    question: str = Field(..., min_length=5, max_length=320)
    access_code: str = Field(..., min_length=1, max_length=64)
