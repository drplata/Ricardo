#!/usr/bin/env bash
# trace_grep.sh — Search JSON-line logs by trace_id, request_id, or any field
#
# Usage:
#   ./scripts/trace_grep.sh <trace_id>                    # grep across all log files
#   ./scripts/trace_grep.sh <request_id> --field request_id
#   ./scripts/trace_grep.sh ERROR --field level            # all ERROR-level entries
#   ./scripts/trace_grep.sh <value> --field <key> --dir /var/log/app
#
# Requires: grep (or jq for pretty output)

set -euo pipefail

VALUE="${1:?Usage: trace_grep.sh <value> [--field <field>] [--dir <dir>] [--pretty]}"
FIELD="trace_id"
LOG_DIR="logs"
PRETTY=false

shift
while [[ $# -gt 0 ]]; do
    case "$1" in
        --field)  FIELD="$2"; shift 2 ;;
        --dir)    LOG_DIR="$2"; shift 2 ;;
        --pretty) PRETTY=true; shift ;;
        *)        echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

if [[ ! -d "$LOG_DIR" ]]; then
    echo "Log directory not found: $LOG_DIR" >&2
    exit 1
fi

# Search all .jsonl files (current + rotated)
FILES=$(find "$LOG_DIR" -name "*.jsonl*" -type f 2>/dev/null | sort)

if [[ -z "$FILES" ]]; then
    echo "No .jsonl files found in $LOG_DIR" >&2
    exit 1
fi

echo "Searching for ${FIELD}=${VALUE} in ${LOG_DIR}/ ..."
echo "---"

if $PRETTY && command -v jq &>/dev/null; then
    grep -h "\"${FIELD}\": \"${VALUE}\"" $FILES 2>/dev/null | jq '.' || echo "(no matches)"
else
    grep -h --color=auto "\"${FIELD}\": \"${VALUE}\"" $FILES 2>/dev/null || echo "(no matches)"
fi
