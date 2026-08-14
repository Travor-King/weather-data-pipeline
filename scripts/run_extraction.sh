#!/bin/bash
# Triggers one live weather extraction and appends the output to a log file.
# Meant to be called by cron on a schedule (see README for setup).
#
# Usage: ./scripts/run_extraction.sh

# Resolve the project root (the folder this script's parent lives in),
# so this works no matter what directory cron calls it from.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$PROJECT_DIR/data/logs"
LOG_FILE="$LOG_DIR/extraction.log"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR" || exit 1

{
    echo "===== Run started: $(date -u '+%Y-%m-%d %H:%M:%S UTC') ====="
    docker compose run --rm app
    echo "===== Run finished: $(date -u '+%Y-%m-%d %H:%M:%S UTC') ====="
    echo ""
} >> "$LOG_FILE" 2>&1
