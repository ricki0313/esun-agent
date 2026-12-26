"""AnalystReport v1: shared report and evidence contracts, without execution logic."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class EvidenceItem(BaseModel):
    """One supplied observation or source excerpt supporting an analyst report."""

    evidence_id: str
    source_type: str
    source_name: str
    source_ref: str | None
    observed_at: datetime | None
    published_at: datetime | None
    collected_at: datetime
    summary: str
    metric: str | None
    value: str | float | None
    unit: str | None


class AnalystReport(BaseModel):
    """Shared output for technical, fundamental, sentiment and news analysts.

    Except schema_version, all fields must be supplied, including nullable
    fields. no_data contradictions are rejected rather than silently fixed.
    This contract does not calculate indicators or invoke any analyst/model.
    """

    schema_version: str = "1.0"
    report_id: str
    ticker: str
    analyst: Literal["technical", "fundamental", "sentiment", "news"]
    trade_date: str
    content_as_of: datetime
    generated_at: datetime
    status: Literal["ok", "partial", "no_data", "error"]
    score: float | None = Field(ge=-1, le=1)
    confidence: float = Field(ge=0, le=1)
    summary: str
    key_points: list[str]
    risks: list[str]
    evidence: list[EvidenceItem]
    data_quality: Literal["good", "fair", "poor", "none"]
    missing_data: list[str]
    details: dict[str, Any]

    @model_validator(mode="after")
    def validate_no_data(self) -> "AnalystReport":
        if self.status == "no_data" and (
            self.score is not None or self.confidence != 0 or self.data_quality != "none"
        ):
            raise ValueError("status='no_data' requires score=None, confidence=0, and data_quality='none'")
        return self
