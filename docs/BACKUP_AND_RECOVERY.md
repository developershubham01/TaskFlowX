# Backup and Recovery Procedures

**Authoritative Data Store**: PostgreSQL (`taskflowx` database, volume `postgres-data`).  
RabbitMQ (`rabbitmq-data`) and Redis (`redis-data`) hold transient delivery/cache/PubSub state; durable workflow definitions, runs, task attempts, outbox events, execution events, and notifications live in PostgreSQL.

## Automated Verification Script

Run [scripts/backup_restore_verify.ps1](file:///C:/Users/shubh/Documents/Codex/2026-12-01/taskflowx-readme-md-master-prompt-md/outputs/TaskFlowX/scripts/backup_restore_verify.ps1) from the `TaskFlowX` root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup_restore_verify.ps1
```

What it does:
1. Dumps the active `taskflowx` database via `pg_dump --no-owner --no-privileges` to `reports/backup/taskflowx_<timestamp>.sql`.
2. Creates a disposable database `taskflowx_restore_test` (never touches the active `taskflowx` database).
3. Restores the SQL dump into `taskflowx_restore_test` with `ON_ERROR_STOP=1`.
4. Verifies `alembic_version` (`5edb2c852910`) and public table count (`24` tables including `alembic_version`).
5. Drops `taskflowx_restore_test`.

## Measured Verification Result (2026-12-01)

- Dump file: `reports/backup/taskflowx_20261201_214420.sql`
- Restored `alembic_version`: `5edb2c852910`
- Restored public table count: `24`
- Status: **PASSED**
