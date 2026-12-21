from typing import TypedDict


class TripState(TypedDict, total=False):
    """Only JSON-compatible values enter the SQLite checkpoint."""

    trip: dict
    messages: list[dict]
    status: str
    options: list[dict]
    discovery: dict
    sections: list[str]
    hotels: dict
    transport: dict
    activities: dict
    report: dict | None
    feedback: str
    issues: list[str]
    corrections: int
