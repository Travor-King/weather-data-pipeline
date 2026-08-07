# Weather Data Pipeline (Docker + PostgreSQL)

A small pipeline that fetches current weather data from the free
[Open-Meteo API](https://open-meteo.com/) (no API key required), loads it
into a pandas DataFrame, appends it to a local CSV file, and writes it into
a PostgreSQL database using `DataFrame.to_sql()` — all orchestrated with
Docker Compose.

## Architecture

```
┌─────────────────┐        ┌──────────────────────┐
│   app container │ -----> │   db container         │
│  (Python script)│  SQL   │  (postgres:16-alpine)  │
│                  │        │                        │
│  1. fetch weather│        │  weather_readings table│
│  2. save to JSON │        │  stored on a named      │
│  3. insert to DB │        │  volume (pgdata)        │
└─────────────────┘        └──────────────────────┘
        │
        v
  ./data/weather_log.json   (bind-mounted to host)
```

- **`app` service** — builds from the local `Dockerfile`, runs `app.py`.
  Runs once (extract → save → insert) and exits; it's not a long-running
  service, so it has no `restart` policy.
- **`db` service** — official `postgres:16-alpine` image.
- **`pgdata` named volume** — Postgres's data directory lives here, so
  data survives `docker compose stop` / `restart` / `down` (without `-v`).
- **`./data` bind mount** — the CSV output file also lands on your host
  machine so you can inspect it directly.

## Requirements

- Docker and Docker Compose installed ([Docker Desktop](https://www.docker.com/products/docker-desktop/) includes both).

## Running it

One command, from the project root:

```bash
docker compose up
```

This will:
1. Build the `app` image from the `Dockerfile`.
2. Start Postgres and wait until it reports healthy.
3. Start the app, which fetches the current weather, writes it to
   `./data/weather_log.json`, and inserts a row into the
   `weather_readings` table in Postgres.

To run it in the background: `docker compose up -d`
To stop everything: `docker compose down`
To stop **and delete the stored data**: `docker compose down -v`

## Verifying it worked

**Check the CSV file:**
```bash
cat data/weather_log.csv
```

**Check the database:**
```bash
docker compose exec db psql -U weather_user -d weather_db -c "SELECT * FROM weather_readings;"
```

**Verify persistence** (the actual requirement being tested):
```bash
docker compose down        # stop and remove containers (but not the volume)
docker compose up          # start again
docker compose exec db psql -U weather_user -d weather_db -c "SELECT * FROM weather_readings;"
# -> the old row(s) are still there, plus a new one from this run
```

## Configuration

All configuration is via environment variables, with defaults already set
in `docker-compose.yml`. Optionally copy `.env.example` to `.env` and edit
it (e.g. to change the location's latitude/longitude).

## Project structure

```
.
├── app.py               # extract -> save -> load pipeline (pandas + SQLAlchemy)
├── Dockerfile            # builds the app image
├── docker-compose.yml    # defines the app + db services and the volume
├── requirements.txt
├── .env.example
├── .gitignore
└── data/                 # weather_log.csv lands here (gitignored)
```

---

## Git / GitHub workflow used for this project

To simulate a real feature-development lifecycle instead of a single
commit dump, this project was built using short-lived feature branches
and Pull Requests merged into `main`. Suggested branch sequence:

| Branch | Purpose |
|---|---|
| `feature/python-extract-script` | Add `app.py` with the extract + save logic |
| `feature/docker-setup` | Add `Dockerfile` and `requirements.txt` |
| `feature/postgres-integration` | Add DB insert logic + `docker-compose.yml` with the persistent volume |
| `feature/docs` | Add this `README.md` |

Each branch is opened as its own Pull Request into `main`, reviewed
(even if self-reviewed for a solo project), and merged with a clear
commit history — rather than one giant commit.

See **"Step-by-step: doing this on GitHub"** below for the exact commands.
