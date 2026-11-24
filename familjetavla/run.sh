#!/usr/bin/with-contenv bashio
# Startar Familjetavlans server. Inställningar läses av servern från /data/options.json
bashio::log.info "Startar Familjetavlan..."
export DATA_DIR=/data
export PORT=8765
exec python3 /app/server.py
