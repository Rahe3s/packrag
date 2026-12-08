[![CI](https://github.com/Rahe3s/packrag/actions/workflows/ci.yml/badge.svg)](https://github.com/Rahe3s/packrag/actions/workflows/ci.yml)

# packrag

## Local development

The database is Postgres 16 with pgvector, run in Docker. It listens on
`localhost:5433` (not 5432, so it can run next to a native Postgres).

```powershell
docker compose up -d          # start the database in the background
docker compose ps             # wait until "db" shows (healthy)
docker compose exec db psql -U packrag -d packrag   # open a SQL prompt
docker compose down           # stop it; data is kept in the "pgdata" volume
docker compose down -v        # stop it and delete all data
```

Copy `.env.example` to `.env`; its `PACKRAG_DATABASE_URL` already points at this database.
Use `127.0.0.1`, not `localhost`, in database URLs: on Windows `localhost` tries IPv6
first and adds about 2 seconds to every new connection.

Create or update the tables with `alembic upgrade head`. Tests use a separate
database, `packrag_test`, which they create themselves, so they never touch your data.
