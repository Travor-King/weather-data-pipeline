# Weather Data Pipeline with Docker

## Overview
This project is a simple data pipeline that fetches weather data from an external API, saves it to a file, and stores it in a PostgreSQL database. The entire setup runs using Docker with multiple containers.

The goal of this project is to demonstrate basic concepts of data engineering such as data extraction, storage, containerization, and working with databases.

## How It Works
The pipeline follows three main steps:

1. **Extract**  
   Weather data is fetched from the Open-Meteo API using a Python script.

2. **Save**  
   The fetched data is stored locally in a CSV file using Pandas.

3. **Load**  
   The data is inserted into a PostgreSQL database table.

The Python application runs once, processes the data, and exits.

## Technologies Used
- Python  
- Pandas  
- Docker & Docker Compose  
- PostgreSQL  
- SQLAlchemy  

## Project Structure
.
├── app.py               # extract -> save -> load pipeline (pandas + SQLAlchemy)
├── Dockerfile            # builds the app image
├── docker-compose.yml    # defines the app + db services and the volume
├── requirements.txt
├── .env.example
├── .gitignore
└── data/              

---

## Running the Project

To start the project, run:

## we use the codes;
docker compose up --build

This will:

Start the PostgreSQL container
Build and run the Python application
Execute the data pipeline
Data Persistence

The PostgreSQL database surely uses a Docker volume to ensure that data is not lost when the container is stopped or restarted.

## I used the following features:
Multi-container setup (Python app + PostgreSQL)
Data extraction from an API
Data processing using Pandas
Data storage in both CSV and database
Retry logic to handle database startup delays

## Troubleshooting

- **`PermissionError` writing to the CSV file (Windows):** usually means the file is open in another program (e.g. Excel). Close it and re-run `docker compose up`.
- **Port 5432 already in use:** something else on your machine is using that port. Change the `db` service's port mapping in `docker-compose.yml` from `"5432:5432"` to `"5433:5432"`.
- **App container exits with a connection error immediately:** the retry logic usually handles Postgres starting slowly, but if it still fails, just run `docker compose up` again.
