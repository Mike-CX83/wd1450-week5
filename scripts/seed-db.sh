#!/usr/bin/env bash
# Operator runs this once after provisioning. Uses an SSM tunnel and verified RDS TLS.
set -euo pipefail
export AWS_PROFILE=mike-atlas AWS_REGION=us-east-2
cd "$(dirname "$0")/../infra"
out() { pulumi stack output "$1"; }
db_host=$(out databaseHost)
instance=$(out instance)
secret=$(out adminSecret)
parameter=$(out readerParameter)
port=${LOCAL_PORT:-15432}
root=$(mktemp -d)
trap '[[ -z "${pid:-}" ]] || kill "$pid" 2>/dev/null || true; rm -rf "$root"' EXIT
curl -fsS https://truststore.pki.rds.amazonaws.com/us-east-2/us-east-2-bundle.pem -o "$root/rds.pem"
params=$(jq -nc --arg host "$db_host" --arg port "$port" '{host:[$host],portNumber:["5432"],localPortNumber:[$port]}')
aws ssm start-session --target "$instance" --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "$params" >"$root/session.log" 2>&1 &
pid=$!
export PGHOST="$db_host" PGHOSTADDR=127.0.0.1 PGPORT="$port" PGDATABASE=cloudlab PGUSER=labadmin
export PGSSLMODE=verify-full PGSSLROOTCERT="$root/rds.pem" PGCONNECT_TIMEOUT=3
for i in {1..30}; do pg_isready -q && break; kill -0 "$pid"; sleep 2; done
export PGPASSWORD="$(aws secretsmanager get-secret-value --secret-id "$secret" --query SecretString --output text | jq -er .password)"
export LAB_READER_PASSWORD="$(aws ssm get-parameter --name "$parameter" --with-decryption --query Parameter.Value --output text)"
psql -X -v ON_ERROR_STOP=1 --single-transaction -f ../backend/src/db-init.sql -f ../scripts/reader.sql
