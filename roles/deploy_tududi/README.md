# Tududi

This role deploys Tududi 2.1.5 with PostgreSQL 18.6 (`18.6-bookworm`).
PostgreSQL runs as the shared application UID/GID. Tududi's entrypoint uses
`PUID`/`PGID` to drop privileges before starting the application. Both services
join `nginxnetwork`; no host ports are published.

## Configuration

`main.yml` passes `v_tududi.db_password` as `tdu_db_password`, alongside the
existing user email, password and session secret. The role generates `.env`
and Compose files under `{{ p_dirs.compose_files }}/tududi`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `tdu_app_version` | `2.1.5` | Tududi image tag |
| `tdu_pg_version` | `18.6-bookworm` | PostgreSQL image tag |
| `tdu_db_password` | `placeholder` | Database password, supplied from the vault |

## Persistent data

Paths are relative to `{{ p_dirs.apps_data }}/tududi`, on the app's ZFS dataset.

| Host directory | Container path | Use |
| --- | --- | --- |
| `postgres18` | `/var/lib/postgresql` | PostgreSQL cluster |
| `uploads` | `/app/uploads` | Attachments and images |
| `backups` | `/app/backups` | Tududi JSON backups |
| `db` | Not mounted | Original SQLite database, retained unchanged |

The SQLite data was migrated using the official 1.15.0 admin instance export
and 2.0.1 import services. The export ran against a copy. Backups and row-count
verification are under
`/mnt/pools/fast/upgrade-backups/tududi-20261106T153114Z/`.
The main table counts match between the original SQLite database and PostgreSQL.

The official import does not carry over sessions, API tokens, CalDAV sync state,
audit logs or notification history. Users must sign in again and recreate API
tokens and CalDAV connections. Other integrations such as two-factor sign-in,
SSO links and push notifications also require setup again if previously used.

## Deployment

Tududi is enabled in `main.yml`. Version 2.1.5 includes `node-cron ~4.6.0`,
which fixes the [DST scheduler bug](https://github.com/chrisvel/tududi/issues/2085)
that previously required stopping the app.

To deploy:

```sh
ansible-playbook main.yml --tags tududi
```

Compose starts PostgreSQL first and waits for its health check before starting
Tududi. No further SQLite migration is needed.

The 2026-11-27 upgrade to 2.1.5 was preceded by the stopped-data ZFS snapshot
`fast/apps-data/tududi@pre-2.1.5-20261127T224258Z` and a protected Compose
configuration backup at
`/mnt/pools/fast/upgrade-backups/tududi-20261127T224258Z/compose`.
The downloaded image contains node-cron 4.6.0 and passed 30 forward-progress
checks across the reported Europe/Berlin DST boundary. Deployment completed
without pending database migrations and the HTTPS endpoint returned 200.
