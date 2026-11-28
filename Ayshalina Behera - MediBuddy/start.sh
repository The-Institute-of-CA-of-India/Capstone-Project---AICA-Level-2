#!/usr/bin/env bash
set -e

echo "=========================================================="
echo " Starting MediBuddy Full Stack via Docker Compose"
echo "=========================================================="

# Ensure .env exists
if [ ! -f .env ]; then
  echo "--> Initializing .env from .env.example..."
  cp .env.example .env
fi

if grep -Eq "^CLEAN_DATA_ON_START=(true|1|True|TRUE)" .env 2>/dev/null || [ "$CLEAN_DATA_ON_START" = "true" ] || [ "$CLEAN_DATA_ON_START" = "1" ]; then
  echo "--> [CLEAN SLATE MODE] CLEAN_DATA_ON_START is active: Database and media will be reset on startup."
fi

echo "--> Building and starting containers..."
docker compose up --build -d

echo ""
echo "=========================================================="
echo " MediBuddy Services Are Starting!"
echo "=========================================================="
echo " - Caregiver Web Dashboard: http://localhost:3001"
echo " - Backend API & Docs:      http://localhost:8000/docs"
echo " - Backend Health Check:    http://localhost:8000/api/health"
echo " - WhatsApp Gateway (WAHA): http://localhost:3000 (Scan QR code)"
echo " - n8n Workflow Automation: http://localhost:5678"
echo "=========================================================="
echo "To view live logs: docker compose logs -f"
echo "To stop:           docker compose down"
echo "=========================================================="
