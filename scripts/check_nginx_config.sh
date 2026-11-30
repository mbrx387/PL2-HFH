#!/usr/bin/env bash
# Prueft die nginx-Konfiguration so, wie sie auf INT und PROD gerendert wird:
# mit genau dem Image aus docker-compose.yml, dem Entrypoint des Images
# (envsubst der Templates + Monitoring-Schalter) und "nginx -t".
#   INT : PUBLIC_HOST=projekthfh.tech, MONITORING_SUBDOMAINS=true
#         -> kuma./netdata.-Subdomains und /kuma-, /netdata-Umleitungen
#   PROD: PUBLIC_HOST=v2202610444932546348.hotsrv.de, Schalter nicht gesetzt
#         -> keine Subdomains (der HFH-Hostname hat keine)
# Laeuft in CI (deploy.yml, Job "test") und lokal: ./scripts/check_nginx_config.sh
# Braucht Docker. Exit 0 = alle Pruefungen bestanden.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -s nginx/certs/fullchain.pem ] || [ ! -s nginx/certs/privkey.pem ]; then
  ./scripts/generate_dev_cert.sh
fi

# Die Datei wird als Datei-Bind-Mount eingebunden; fehlt sie, legt Docker
# einen Ordner an. Fuer die Pruefung reicht eine leere Datei.
created_htpasswd=false
if [ ! -e nginx/htpasswd.monitoring ]; then
  : > nginx/htpasswd.monitoring
  created_htpasswd=true
fi
cleanup() { if [ "$created_htpasswd" = true ]; then rm -f nginx/htpasswd.monitoring; fi; }
trap cleanup EXIT

image="$(grep -E '^\s+image: nginx:' docker-compose.yml | awk '{print $2}')"
toggle="nginx/docker-entrypoint.d/40-monitoring-toggle.sh"

# render <PUBLIC_HOST> <MONITORING_SUBDOMAINS> -> gibt "nginx -T" aus
render() {
  local extra=()
  if [ -f "$toggle" ]; then
    extra+=(-v "$PWD/$toggle:/docker-entrypoint.d/40-monitoring-toggle.sh:ro")
  fi
  docker run --rm \
    -e PUBLIC_HOST="$1" \
    -e MONITORING_SUBDOMAINS="$2" \
    -e 'NGINX_ENVSUBST_FILTER=^PUBLIC_HOST$' \
    -e NGINX_ENVSUBST_OUTPUT_DIR=/etc/nginx \
    -e NGINX_ENTRYPOINT_QUIET_LOGS=1 \
    -v "$PWD/nginx/nginx.conf:/etc/nginx/nginx.conf:ro" \
    -v "$PWD/nginx/conf.d:/etc/nginx/conf.d:ro" \
    -v "$PWD/nginx/templates:/etc/nginx/templates:ro" \
    -v "$PWD/nginx/certs:/etc/nginx/certs:ro" \
    -v "$PWD/nginx/htpasswd.monitoring:/etc/nginx/htpasswd.monitoring:ro" \
    ${extra[@]+"${extra[@]}"} \
    "$image" sh -c '/docker-entrypoint.sh nginx -t >/dev/null 2>&1 || { nginx -t; exit 1; }; nginx -T 2>/dev/null'
}

failed=0
expect() { # expect <Konfiguration> <Text>
  if grep -qF -- "$2" <<<"$1"; then echo "  ok       $2"; else echo "  FEHLT    $2"; failed=1; fi
}
reject() { # reject <Konfiguration> <Text>
  if grep -qF -- "$2" <<<"$1"; then echo "  VERBOTEN $2"; failed=1; else echo "  ok       kein '$2'"; fi
}

echo "== INT (projekthfh.tech, MONITORING_SUBDOMAINS=true)"
int_conf="$(render projekthfh.tech true)" || { echo "  nginx -t fehlgeschlagen"; exit 1; }
expect "$int_conf" "server_name projekthfh.tech localhost;"
expect "$int_conf" "server_name kuma.projekthfh.tech;"
expect "$int_conf" "server_name netdata.projekthfh.tech;"
expect "$int_conf" "return 301 https://kuma.projekthfh.tech/;"
expect "$int_conf" "return 301 https://netdata.projekthfh.tech/;"

prod_host=v2202610444932546348.hotsrv.de
echo "== PROD ($prod_host, MONITORING_SUBDOMAINS nicht gesetzt)"
prod_conf="$(render "$prod_host" "")" || { echo "  nginx -t fehlgeschlagen"; exit 1; }
expect "$prod_conf" "server_name $prod_host localhost;"
reject "$prod_conf" "kuma."
reject "$prod_conf" "netdata."

if [ "$failed" -ne 0 ]; then
  echo "nginx-Pruefung FEHLGESCHLAGEN"
  exit 1
fi
echo "nginx-Pruefung OK"
