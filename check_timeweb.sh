#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PART="${1:-}"
if [[ -z "$PART" ]]; then
  echo "Usage: ./check_timeweb.sh <1|2|3|4|all|path-to-file> [extra args...]"
  echo ""
  echo "Examples:"
  echo "  ./check_timeweb.sh 1 --check-imap --only-valid"
  echo "  ./check_timeweb.sh 2 --check-pop3 --only-valid"
  echo "  ./check_timeweb.sh 3 --check-imap --check-pop3 --only-valid"
  echo "  ./check_timeweb.sh all --check-imap --only-valid"
  echo ""
  echo "If no extra args are given, defaults to: --check-imap --only-valid"
  exit 1
fi
shift || true

if [[ "$PART" =~ ^[0-9]+$ ]]; then
  FILE="emails/timeweb_chunks/timeweb_part${PART}.txt"
elif [[ "$PART" == "all" ]]; then
  FILE="emails/timeweb.txt"
else
  FILE="$PART"
fi

if [[ ! -f "$FILE" ]]; then
  echo "File not found: $FILE" >&2
  exit 1
fi

# Default checks if none specified
if [[ $# -eq 0 ]]; then
  EXTRA=(--check-imap --only-valid)
else
  EXTRA=("$@")
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"
if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
fi

echo "==> Checking: $FILE"
echo "==> Python:   $PYTHON_BIN"
echo "==> Args:     ${EXTRA[*]}"
echo ""
exec "$PYTHON_BIN" -m application.main --file "$FILE" --service timeweb "${EXTRA[@]}"
