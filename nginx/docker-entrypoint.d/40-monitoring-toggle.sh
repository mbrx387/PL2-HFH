#!/bin/sh
# Monitoring-Subdomains ein- oder ausschalten. Laeuft im nginx-Container nach
# 20-envsubst-on-templates.sh (Reihenfolge nach Dateiname), beim Start und
# beim Deploy vor dem Reload (deploy-server.yml).
#   MONITORING_SUBDOMAINS=true -> gerenderte Dateien in /etc/nginx/monitoring
#                                 bleiben (INT: kuma./netdata.-Subdomains)
#   sonst                      -> Dateien werden geloescht (PROD)
# nginx bindet sie per Glob ein, eine leere Mappe ist also gueltig.
set -eu

if [ "${MONITORING_SUBDOMAINS:-}" = "true" ]; then
  exit 0
fi
rm -f /etc/nginx/monitoring/*
