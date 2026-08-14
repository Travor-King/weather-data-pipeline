# Weather Data Pipeline (Docker + PostgreSQL)

A small pipeline that fetches weather data from the free
[Open-Meteo API](https://open-meteo.com/) (no API key required) — either
**live** current weather, or **historical** weather for any past date —
loads it into a pandas DataFrame, saves it to its own timestamped CSV
file, and writes it into a PostgreSQL database using `DataFrame.to_sql()`
— all orchestrated with Docker Compose.

## Architecture

```
┌─────────────────┐        ┌──────────────────────┐
│   app container │ -----> │   db container         │
│  (Python script)│  SQL   │  (postgres:16-alpine)  │
│                  │        │                        │
│  1. fetch weather│        │  weather_readings /     │
│  2. save to CSV │        │  historical_weather_    │
│  3. insert to DB │        │  readings tables,       │
│    (12 params)   │        │  stored on a named       │
│                  │        │  volume (pgdata)        │
└─────────────────┘        └──────────────────────┘
        │
        v
  ./data/*.csv   (one new timestamped file per run, bind-mounted to host)
```

- **`app` service** — builds from the local `Dockerfile`, runs `app.py`.
  Runs once (extract → save → insert) and exits; it's not a long-running
  service, so it has no `restart` policy. Can also be triggered
  independently with `docker compose run --rm app` without restarting
  `db` — see below.
- **`db` service** — official `postgres:16-alpine` image.
- **`pgdata` named volume** — Postgres's data directory lives here, so
  data survives `docker compose stop` / `restart` / `down` (without `-v`).
- **`./data` bind mount** — each run's CSV file lands here with its own
  timestamped filename, so you can inspect any individual extraction
  directly without it being overwritten by later runs.

## Weather data collected

Each reading captures 12 weather parameters from Open-Meteo, in both live and historical mode:

| Column | Meaning | Unit |
|---|---|---|
| `temperature_c` | Air temperature | °C |
| `humidity_pct` | Relative humidity | % |
| `dew_point_c` | Dew point temperature | °C |
| `feels_like_c` | Apparent ("feels like") temperature | °C |
| `precipitation_mm` | Precipitation in the last hour | mm |
| `cloud_cover_pct` | Total cloud cover | % |
| `pressure_msl_hpa` | Air pressure at sea level | hPa |
| `surface_pressure_hpa` | Air pressure at ground level | hPa |
| `windspeed_kmh` | Wind speed | km/h |
| `wind_direction_deg` | Wind direction | ° |
| `wind_gusts_kmh` | Maximum wind gust in the last hour | km/h |
| `weathercode` | Numeric WMO weather condition code | code |

Plus `reading_time` (when the weather was measured), `latitude`/`longitude`, and `inserted_at` (when the row was written to the database).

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
3. Start the app, which fetches the current weather, writes it to a new
   timestamped CSV file in `./data/`, and inserts a row into the
   `weather_readings` table in Postgres.

To run it in the background: `docker compose up -d`
To stop everything: `docker compose down`
To stop **and delete the stored data**: `docker compose down -v`

## Running extra readings without restarting Postgres

`docker compose up`/`down` starts and stops **every** service, including the database — not ideal if you just want another reading without disturbing Postgres. `docker compose run` starts a one-off container for a single service only, leaving everything else untouched:

```bash
docker compose up -d          # start db once, leave it running in the background
docker compose run --rm app   # get a live reading
docker compose run --rm app   # get another one, any time, without touching db
```

`--rm` cleans up the one-off container automatically once it finishes, so repeated runs don't leave a pile of stopped containers behind.

## Automating readings on a schedule (production-style)

The `app` container is intentionally a one-shot job — it runs once and exits, rather than looping forever. That's what makes it schedulable: something *outside* the container decides when to trigger it, rather than the app managing its own timing.

For a small deployment, the simplest real option is triggering `docker compose run --rm app` on an interval using the host machine's own scheduler. Helper scripts are included for both platforms, and both log every run's output so you can check history later.

**Linux/Mac (cron):**
```bash
chmod +x scripts/run_extraction.sh
crontab -e
```
Add a line like this to run every hour, on the hour:
```
0 * * * * /full/path/to/weather-pipeline/scripts/run_extraction.sh
```

**Windows (Task Scheduler):**
1. Open **Task Scheduler** → **Create Basic Task...**
2. Name it, e.g. `Weather Pipeline Hourly`.
3. Trigger: **Daily**, then set it to recur every 1 hour (or use **Repeat task every: 1 hour** under the trigger's advanced settings).
4. Action: **Start a program**.
   - Program/script: `powershell.exe`
   - Add arguments: `-ExecutionPolicy Bypass -File "C:\full\path\to\weather-pipeline\scripts\run_extraction.ps1"`
5. Finish, then right-click the task → **Run** once to confirm it works before trusting the schedule.

**Checking on scheduled runs:**
```bash
cat data/logs/extraction.log        # Mac/Linux
type data\logs\extraction.log       # Windows
```

This is a reasonable approach for a small, single-machine deployment. At larger scale, the same idea is handled by dedicated tools instead of host cron — a workflow orchestrator like Airflow, or a cloud-native scheduled trigger (e.g. Kubernetes CronJobs, AWS EventBridge) — which add retries, alerting, and a run-history dashboard on top of the same basic idea: trigger the one-shot job on a schedule, keep scheduling logic separate from the job itself.

## Fetching historical weather data

By default, the pipeline fetches **live** current weather. You can also fetch **historical** weather for any past date, using a separate Open-Meteo endpoint that returns hourly readings for that entire day.

`docker compose up` always runs the app in live mode with no arguments — to pass a date, use `docker compose run` instead, which lets you override the command for a one-off run:

```bash
docker compose run --rm app python app.py --date 2024-01-15
```

- `--date` accepts any past date in `YYYY-MM-DD` format. Today or future dates are rejected, since only completed days are available historically.
- Each historical run fetches **24 hourly readings** for that day (not just one snapshot), and saves them to a **separate table**, `historical_weather_readings`, and its own timestamped file like `data/historical_weather_log_2024-01-15_20260813_102033.csv` — live and historical data are kept apart rather than mixed into the same table or file.
- You can run this repeatedly for as many different dates as you like; each run adds its readings without erasing previous ones.
- Note: `db` needs to be running first. If you haven't already run `docker compose up` at least once, start it in the background first with `docker compose up -d`, then run the historical command above.

Example for a different date:
```bash
docker compose run --rm app python app.py --date 2020-03-01
```

## Viewing what's stored in Postgres

The database isn't a file you can just open — Postgres runs as its own service inside the `db` container, and you interact with it by sending it SQL queries. The simplest way to see everything the pipeline has saved is to query it directly through `psql` (Postgres's command-line client), running inside the already-live `db` container:

```bash
docker compose exec db psql -U weather_user -d weather_db -c "SELECT * FROM weather_readings;"
```

**What this command is actually doing:**

- `docker compose exec db` — run a command *inside* the already-running `db` container, rather than starting a new one.
- `psql` — Postgres's command-line client, used to talk directly to the database.
- `-U weather_user -d weather_db` — connect as this user, to this specific database.
- `-c "SELECT * FROM weather_readings;"` — the SQL query itself: return every row from the `weather_readings` table.

You can swap the query for anything else supported by SQL, for example:

```bash
# Just the most recent live reading
docker compose exec db psql -U weather_user -d weather_db -c "SELECT * FROM weather_readings ORDER BY reading_time DESC LIMIT 1;"

# How many live readings have been saved in total
docker compose exec db psql -U weather_user -d weather_db -c "SELECT COUNT(*) FROM weather_readings;"

# All historical readings saved for a specific date
docker compose exec db psql -U weather_user -d weather_db -c "SELECT * FROM historical_weather_readings WHERE reading_time::date = '2024-01-15';"
```

For a fuller interactive session (rather than one-off `-c` queries), you can also drop into `psql` directly:

```bash
docker compose exec db psql -U weather_user -d weather_db
```
This opens an interactive prompt where you can run multiple queries in a row; type `\q` to exit back to your terminal.

## Verifying it worked

**Check the CSV file:**
```bash
ls data/                          # find the most recent weather_log_*.csv
cat data/weather_log_<timestamp>.csv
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
├── app.py                    # extract -> save -> load pipeline (pandas + SQLAlchemy)
├── Dockerfile                 # builds the app image
├── docker-compose.yml         # defines the app + db services and the volume
├── requirements.txt
├── .env.example
├── .gitignore
├── scripts/
│   ├── run_extraction.sh      # cron helper (Linux/Mac)
│   └── run_extraction.ps1     # Task Scheduler helper (Windows)
└── data/                      # generated at runtime, gitignored:
                                #   one timestamped *.csv per run, plus logs/
```

## Troubleshooting

- **`PermissionError` writing to the CSV file (Windows):** usually means the file is open in another program (e.g. Excel). Close it and re-run `docker compose up`.
- **Port 5432 already in use:** something else on your machine is using that port. Change the `db` service's port mapping in `docker-compose.yml` from `"5432:5432"` to `"5433:5432"`.
- **App container exits with a connection error immediately:** the retry logic usually handles Postgres starting slowly, but if it still fails, just run `docker compose up` again.
- **`dependency failed to start: container ... is unhealthy` after a full volume wipe (`docker compose down -v`):** a fresh Postgres init can take slightly longer than the default healthcheck patience allows. This is fixed by the `start_period: 15s` setting already in `docker-compose.yml`; if it still happens, simply re-run `docker compose up`.
- **`port is already allocated` after cloning into a new folder:** an old container from a previous copy of this project is likely still running and holding the port. Run `docker ps` to find it, then `docker stop <container-name>`.
- **Insert fails with a column-related error after pulling a newer version of this project:** the database table schema changed (more weather columns were added) but `CREATE TABLE IF NOT EXISTS` only creates a table if it's missing entirely — it won't add columns to a table that already exists from an older run. Run `docker compose down -v` to fully reset the volume and let Postgres rebuild the table with the current schema. This is a normal "schema migration" issue — in a real production system it'd be handled with a proper migration tool instead of a full reset, but a clean rebuild is fine for a project this size.

---

## Git / GitHub workflow used for this project

To simulate a real feature-development lifecycle instead of a single
commit dump, this project was built using short-lived feature branches
and Pull Requests merged into `main`. Actual branch sequence used:

| Branch | Purpose |
|---|---|
| `feature/python-extract-script` | Add `app.py` with the extract, save, and load logic (pandas + SQLAlchemy) |
| `feature/docker-setup` | Add `Dockerfile` and `requirements.txt` |
| `feature/env-config` | Add `.env.example` documenting required environment variables |
| `feature/docs` | Add README usage instructions and a troubleshooting section |
| `fix/healthcheck-grace-period` | Fix a false "unhealthy" status on fresh volume initialization, found through testing a full `docker compose down -v` |
| `docs/database-viewing-instructions` | Document how to query and view stored data in Postgres |

Each branch was opened as its own Pull Request into `main`, reviewed,
and merged with a clear commit history — rather than one giant commit.
