#!/usr/bin/env bash
# Runs as root on the dedicated Week 5 EC2 host through SSH over Session Manager.
set -Eeuo pipefail
action=${1:?action required}
sha=${2:?release required}
[[ $sha =~ ^[0-9a-f]{40}$ ]] || exit 2
state=/var/lib/week5
install -d -m 0700 "$state"
exec 9>"$state/lock"
flock -w 60 9
launch() {
  local image=$1 log_group
  log_group=$(cat /etc/week5/log-group)
  docker run -d --name week5-api --restart unless-stopped --read-only --tmpfs /tmp \
    --cap-drop ALL --security-opt no-new-privileges --env-file /etc/week5/api.env \
    -v /etc/week5/rds.pem:/run/certs/rds.pem:ro -p 8080:8080 \
    --log-driver awslogs --log-opt awslogs-region=us-east-2 --log-opt "awslogs-group=$log_group" \
    --log-opt "awslogs-stream=api-${image##*:}" "$image"
}
restore() {
  [[ -f "$state/$sha.previous" ]] || return 0
  local previous
  previous=$(cat "$state/$sha.previous")
  docker rm -f week5-api >/dev/null 2>&1 || true
  if [[ -n "$previous" ]]; then launch "$previous"; fi
}
case "$action" in
  apply)
    image="week5-api:$sha"
    docker image inspect "$image" >/dev/null
    previous=$(docker inspect --format '{{.Config.Image}}' week5-api 2>/dev/null || true)
    if [[ "$previous" == "$image" ]]; then
      # A retry of this release did not replace the running image.
      rm -f "$state/$sha.previous"
      exit 0
    fi
    printf '%s' "$previous" >"$state/$sha.previous"
    docker rm -f week5-api >/dev/null 2>&1 || true
    trap 'restore' ERR
    launch "$image"
    # Verify the RDS query inside the container before the frontend changes.
    for attempt in {1..25}; do
      if docker exec week5-api node -e "fetch('http://127.0.0.1:8080/api/data',{headers:{'X-Lab-Origin':process.env.ORIGIN_TOKEN}}).then(async r=>{if(!r.ok||!(await r.json()).length)process.exit(1)}).catch(()=>process.exit(1))"; then exit 0; fi
      sleep 2
    done
    restore; exit 1 ;;
  rollback) restore ;;
  *) exit 2 ;;
esac
