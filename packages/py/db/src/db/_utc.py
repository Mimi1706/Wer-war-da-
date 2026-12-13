from datetime import UTC, datetime


def utc_now_naive() -> datetime:
    """Naive UTC now, so timestamp columns stay consistent across database drivers."""
    return datetime.now(UTC).replace(tzinfo=None)
