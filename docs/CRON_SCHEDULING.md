# Cron Scheduling & Misfire Policies

## Trigger Lifecycle

```mermaid
sequenceDiagram
  participant S as Scheduler
  participant C as CronScheduler (croniter + ZoneInfo)
  participant DB as PostgreSQL

  S->>DB: SELECT workflow_schedules WHERE enabled=true AND next_fire_at <= now FOR UPDATE SKIP LOCKED
  S->>C: evaluate_due_occurrences(schedule)
  C-->>S: (occurrences_utc, new_next_fire_at_utc)
  S->>DB: INSERT workflow_runs ON CONFLICT (schedule_id, scheduled_for) DO NOTHING
  S->>DB: INSERT task_runs (PENDING) + UPDATE next_fire_at
```

## DST & Misfire Policies
- **DST Policy**: Nonexistent spring-forward local times are skipped to the next valid occurrence; repeated fall-back local times execute once on `fold=0`.
- **Misfire Policies**:
  - `SKIP`: Skips missed slots older than 60s and advances `next_fire_at` to the next future slot.
  - `FIRE_ONCE`: Fires once for the latest due slot and advances `next_fire_at` to the next future slot.
  - `CATCH_UP`: Fires up to `scheduler_max_catch_up` (default `5`) missed slots in chronological order.
