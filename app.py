import os
import sys
import time
import argparse
from datetime import datetime, timezone, timedelta

import requests
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError


DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "weather_db")
DB_USER = os.getenv("DB_USER", "weather_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "weather_pass")

LATITUDE = os.getenv("LATITUDE", "51.5074")
LONGITUDE = os.getenv("LONGITUDE", "-0.1278")

DATA_DIR = os.getenv("DATA_DIR", "/app/data")

MAX_DB_RETRIES = 10
RETRY_DELAY_SECONDS = 3

# Same variable names work for both the "current" (live) and "hourly" (historical)
# Open-Meteo endpoints, so this one list drives both fetch functions.
WEATHER_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "apparent_temperature",
    "precipitation",
    "cloud_cover",
    "pressure_msl",
    "surface_pressure",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "weather_code",
]

# Maps Open-Meteo's field names to our own table column names.
FIELD_TO_COLUMN = {
    "temperature_2m": "temperature_c",
    "relative_humidity_2m": "humidity_pct",
    "dew_point_2m": "dew_point_c",
    "apparent_temperature": "feels_like_c",
    "precipitation": "precipitation_mm",
    "cloud_cover": "cloud_cover_pct",
    "pressure_msl": "pressure_msl_hpa",
    "surface_pressure": "surface_pressure_hpa",
    "wind_speed_10m": "windspeed_kmh",
    "wind_direction_10m": "wind_direction_deg",
    "wind_gusts_10m": "wind_gusts_kmh",
    "weather_code": "weathercode",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch weather data - live (default) or historical for a given date."
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Historical date in YYYY-MM-DD format. If omitted, fetches live current weather instead.",
    )
    args = parser.parse_args()

    if args.date:
        try:
            requested = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            print(f"[extract] Invalid --date '{args.date}'. Expected format: YYYY-MM-DD.")
            sys.exit(1)

        if requested >= datetime.now(timezone.utc).date():
            print(f"[extract] '{args.date}' is today or in the future. "
                  f"Omit --date to fetch live weather instead.")
            sys.exit(1)

    return args


def fetch_weather(lat: str, lon: str) -> pd.DataFrame:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": ",".join(WEATHER_VARIABLES),
    }

    print(f"[extract] Requesting weather for lat={lat}, lon={lon}")
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    current = response.json()["current"]

    row = {
        "reading_time": pd.to_datetime(current["time"], utc=True),
        "latitude": float(lat),
        "longitude": float(lon),
    }
    for field, column in FIELD_TO_COLUMN.items():
        row[column] = current[field]

    df = pd.DataFrame([row])
    print(f"[extract] Got reading:\n{df.to_string(index=False)}")
    return df


def fetch_historical_weather(lat: str, lon: str, date_str: str) -> pd.DataFrame:
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": date_str,
        "end_date": date_str,
        "hourly": ",".join(WEATHER_VARIABLES),
        "timezone": "UTC",
    }

    print(f"[extract] Requesting historical weather for {date_str} at lat={lat}, lon={lon}")
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    hourly = response.json()["hourly"]

    data = {
        "reading_time": pd.to_datetime(hourly["time"], utc=True),
        "latitude": float(lat),
        "longitude": float(lon),
    }
    for field, column in FIELD_TO_COLUMN.items():
        data[column] = hourly[field]

    df = pd.DataFrame(data)
    print(f"[extract] Got {len(df)} hourly readings for {date_str}")
    return df


def generate_filename(historical_date: str = None) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if historical_date:
        return f"historical_weather_log_{historical_date}_{timestamp}.csv"
    return f"weather_log_{timestamp}.csv"


def save_to_file(df: pd.DataFrame, directory: str, filename: str) -> str:
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)

    df.to_csv(path, index=False)
    print(f"[save] Wrote {len(df)} row(s) to new file: {path}")
    return path


def get_engine():
    connection_string = (
        f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    engine = create_engine(connection_string)

    last_error = None
    for attempt in range(1, MAX_DB_RETRIES + 1):
        try:
            with engine.connect():
                pass
            print(f"[load] Connected to Postgres on attempt {attempt}")
            return engine
        except OperationalError as e:
            last_error = e
            print(f"[load] DB not ready (attempt {attempt}/{MAX_DB_RETRIES}), retrying...")
            time.sleep(RETRY_DELAY_SECONDS)

    print("[load] Could not connect to the database. Exiting.")
    raise last_error


def ensure_table(engine, table_name: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(
            f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                id SERIAL PRIMARY KEY,
                reading_time TIMESTAMPTZ NOT NULL,
                latitude DOUBLE PRECISION NOT NULL,
                longitude DOUBLE PRECISION NOT NULL,
                temperature_c DOUBLE PRECISION,
                humidity_pct DOUBLE PRECISION,
                dew_point_c DOUBLE PRECISION,
                feels_like_c DOUBLE PRECISION,
                precipitation_mm DOUBLE PRECISION,
                cloud_cover_pct DOUBLE PRECISION,
                pressure_msl_hpa DOUBLE PRECISION,
                surface_pressure_hpa DOUBLE PRECISION,
                windspeed_kmh DOUBLE PRECISION,
                wind_direction_deg DOUBLE PRECISION,
                wind_gusts_kmh DOUBLE PRECISION,
                weathercode INTEGER,
                inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        ))


def insert_reading(engine, df: pd.DataFrame, table_name: str) -> None:
    df.to_sql(table_name, engine, if_exists="append", index=False)
    print(f"[load] Inserted {len(df)} row(s) into {table_name} table")


def main():
    args = parse_args()

    if args.date:
        try:
            df = fetch_historical_weather(LATITUDE, LONGITUDE, args.date)
        except requests.RequestException as e:
            print(f"[extract] Failed to fetch historical weather data: {e}")
            sys.exit(1)
        table_name = "historical_weather_readings"
        filename = generate_filename(historical_date=args.date)
    else:
        try:
            df = fetch_weather(LATITUDE, LONGITUDE)
        except requests.RequestException as e:
            print(f"[extract] Failed to fetch weather data: {e}")
            sys.exit(1)
        table_name = "weather_readings"
        filename = generate_filename()

    save_to_file(df, DATA_DIR, filename)

    engine = get_engine()
    ensure_table(engine, table_name)
    insert_reading(engine, df, table_name)

    print("[pipeline] Done.")


if __name__ == "__main__":
    main()
