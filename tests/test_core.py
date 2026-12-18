from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.schemas import CustomModel, UTCDateTime


def test_only_explicit_utc_fields_are_normalized_including_containers() -> None:
    class Example(CustomModel):
        created_at: UTCDateTime
        history: list[UTCDateTime]
        indexed: dict[str, UTCDateTime]
        original: datetime

    timestamp = datetime.fromisoformat("2026-01-02T03:04:05.123456+08:00")
    model = Example(
        created_at=timestamp,
        history=[datetime.fromisoformat("2026-01-02T03:04:05+08:00")],
        indexed={"updated": datetime.fromisoformat("2026-01-02T03:04:05.12-05:00")},
        original=timestamp,
    )

    assert model.created_at.tzinfo is UTC
    assert model.original is timestamp
    assert model.model_dump(mode="json") == {
        "created_at": "2026-01-01T19:04:05.123456Z",
        "history": ["2026-01-01T19:04:05Z"],
        "indexed": {"updated": "2026-01-02T08:04:05.120000Z"},
        "original": "2026-01-02T03:04:05.123456+08:00",
    }
    schema = Example.model_json_schema(mode="serialization")
    assert schema["properties"]["created_at"]["format"] == "date-time"

    with pytest.raises(ValidationError, match="timezone"):
        Example(created_at=datetime(2026, 1, 2), history=[], indexed={}, original=timestamp)


@pytest.mark.parametrize("timestamp", ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"))
def test_utc_overflow_is_rejected_during_validation(timestamp: str) -> None:
    class Example(CustomModel):
        created_at: UTCDateTime

    with pytest.raises(ValidationError, match="UTC"):
        Example(created_at=datetime.fromisoformat(timestamp))
