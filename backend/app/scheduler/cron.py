"""Cron expression evaluator with IANA timezone, DST, and misfire policy support."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from croniter import croniter

from app.db.base import utc_now
from app.db.models import MisfirePolicy, WorkflowSchedule


def next_occurrence_utc(cron_expression: str, timezone_name: str, after_utc: datetime) -> datetime:
    """Compute the next valid UTC occurrence after `after_utc` in `timezone_name`.

    DST policy:
    - Nonexistent local times (spring forward) are skipped to the next valid occurrence.
    - Repeated local times (fall back) run once on the first occurrence (fold=0).
    """
    tz = ZoneInfo(timezone_name)
    local_ref = after_utc.astimezone(tz)
    iterator = croniter(cron_expression, local_ref)

    for _ in range(10):
        candidate: datetime = iterator.get_next(datetime)
        if candidate.tzinfo is None:
            candidate = candidate.replace(tzinfo=tz, fold=0)
        else:
            candidate = candidate.replace(fold=0)
        # Verify the local wall time exists (round-trip through UTC)
        round_trip = candidate.astimezone(UTC).astimezone(tz)
        if (round_trip.hour, round_trip.minute) == (candidate.hour, candidate.minute):
            utc_dt = candidate.astimezone(UTC)
            if utc_dt > after_utc:
                return utc_dt
    return (after_utc + timedelta(minutes=1)).astimezone(UTC)


class CronScheduler:
    """Deterministic cron evaluator using an injectable UTC clock."""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = utc_now,
        max_catch_up: int = 5,
    ) -> None:
        self._clock = clock
        self._max_catch_up = max_catch_up

    def evaluate_due_occurrences(
        self, schedule: WorkflowSchedule
    ) -> tuple[list[datetime], datetime | None]:
        """Return (occurrences_to_fire_utc, new_next_fire_at_utc) for a schedule."""
        if not schedule.enabled or schedule.next_fire_at is None:
            return [], schedule.next_fire_at

        now_utc = self._clock()
        if schedule.next_fire_at > now_utc:
            return [], schedule.next_fire_at

        due: list[datetime] = []
        cursor = schedule.next_fire_at
        # Collect up to max_catch_up + 1 occurrences <= now_utc to bound work.
        while cursor <= now_utc and len(due) <= self._max_catch_up + 20:
            due.append(cursor)
            cursor = next_occurrence_utc(schedule.cron_expression, schedule.timezone, cursor)

        # Advance cursor past now_utc if there were more than the scan cap
        while cursor <= now_utc:
            cursor = next_occurrence_utc(schedule.cron_expression, schedule.timezone, cursor)

        if schedule.misfire_policy == MisfirePolicy.SKIP:
            # Fire only if we're within 60s of the latest due slot; otherwise skip missed slots.
            latest = due[-1]
            if (now_utc - latest) <= timedelta(seconds=60):
                return [latest], cursor
            return [], cursor

        if schedule.misfire_policy == MisfirePolicy.FIRE_ONCE:
            return [due[-1]], cursor

        # MisfirePolicy.CATCH_UP: bounded catch-up up to max_catch_up
        return due[: self._max_catch_up], cursor
