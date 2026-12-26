#!/bin/sh
# Imports the triage workflow into n8n's database and publishes it, so the
# webhook is live as soon as n8n starts. Safe to run again: the workflow has a
# fixed id, so a re-import replaces it.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
n8n import:workflow --input="$DIR/ticket-triage.json"
n8n publish:workflow --id=localdeskTriage01
