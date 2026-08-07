import os
import sys
import time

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

DATA_FILE = os.getenv("DATA_FILE", "/app/data/weather_log.csv")

MAX_DB_RETRIES = 10
RETRY_DELAY_SECONDS = 3


def fetch_weather(lat: str, lon: str) -> pd.DataFrame:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": lat, "longitude": lon, "current_weather": "true"}

    print(f"[extract] Requesting weather for lat={lat}, lon={lon}")
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    current = response.json()["current_weather"]

    df = pd.DataFrame([{
        "reading_time": pd.Timestamp.now(tz="UTC"),
        "latitude": float(lat),
        "longitude": float(lon),
        "temperature_c": current["temperature"],
        "windspeed_kmh": current["windspeed"],
        "weathercode": current["weathercode"],
    }])
    print(f"[extract] Got reading:\n{df.to_string(index=False)}")
    return df


def save_to_file(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)

    if os.path.exists(path):
        existing = pd.read_csv(path, parse_dates=["reading_time"])
        combined = pd.concat([existing, df], ignore_index=True)
    else:
        combined = df

    combined.to_csv(path, index=False)
    print(f"[save] Wrote reading to {path} ({len(combined)} total records)")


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


def ensure_table(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text(
            """
            CREATE TABLE IF NOT EXISTS weather_readings (
                id SERIAL PRIMARY KEY,
                reading_time TIMESTAMPTZ NOT NULL,
                latitude DOUBLE PRECISION NOT NULL,
                longitude DOUBLE PRECISION NOT NULL,
                temperature_c DOUBLE PRECISION NOT NULL,
                windspeed_kmh DOUBLE PRECISION NOT NULL,
                weathercode INTEGER NOT NULL,
                inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        ))


def insert_reading(engine, df: pd.DataFrame) -> None:
    df.to_sql("weather_readings", engine, if_exists="append", index=False)
    print("[load] Inserted reading into weather_readings table")


def main():
    try:
        df = fetch_weather(LATITUDE, LONGITUDE)
    except requests.RequestException as e:
        print(f"[extract] Failed to fetch weather data: {e}")
        sys.exit(1)

    save_to_file(df, DATA_FILE)

    engine = get_engine()
    ensure_table(engine)
    insert_reading(engine, df)

    print("[pipeline] Done.")


if __name__ == "__main__":
    main()
