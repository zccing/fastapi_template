from datetime import datetime

import pytest
from pydantic import ValidationError

from src.schemas import CustomModel, UTCDateTime
from src.utils import generate_random_alphanum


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


def test_random_alphanum_validates_length() -> None:
    value = generate_random_alphanum(32)

    assert len(value) == 32
    assert value.isalnum()

    with pytest.raises(ValueError, match="positive"):
        generate_random_alphanum(0)
