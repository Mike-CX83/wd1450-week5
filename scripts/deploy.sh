#!/usr/bin/env bash
set -Eeuo pipefail
: "${INSTANCE_ID:?}" "${BUCKET:?}" "${DISTRIBUTION:?}" "${SITE_URL:?}" "${GITHUB_SHA:?}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
host="ubuntu@$INSTANCE_ID"
# Authorize the runner key for this host, then reuse one verified SSH session.
aws ec2-instance-connect send-ssh-public-key --instance-id "$INSTANCE_ID" --instance-os-user ubuntu \
  --ssh-public-key "file://$SSH_KEY_FILE.pub" --query Success --output json | jq -e '. == true'
ssh_opts=(-o "ControlPath=$tmp/mux" -o ControlMaster=auto -o ControlPersist=15m -i "$SSH_KEY_FILE" -o BatchMode=yes -o StrictHostKeyChecking=yes
  -o "UserKnownHostsFile=$SSH_HOSTS_FILE" -o "ProxyCommand=aws ssm start-session --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p")
ssh "${ssh_opts[@]}" -MNf "$host"
trap 'ssh -S "$tmp/mux" -O exit "$host" 2>/dev/null || true; rm -rf "$tmp"' EXIT
remote() { ssh "${ssh_opts[@]}" "$host" "$@"; }
invalidate() {
  local id
  id=$(aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION" --paths '/' '/index.html' --query Invalidation.Id --output text)
  aws cloudfront wait invalidation-completed --distribution-id "$DISTRIBUTION" --id "$id"
}
has_old=false
# A failed read must never be mistaken for a first deployment.
count=$(aws s3api list-objects-v2 --bucket "$BUCKET" --prefix index.html --output json | jq '[.Contents[]? | select(.Key == "index.html")] | length')
if [[ $count != 0 ]]; then aws s3 cp "s3://$BUCKET/index.html" "$tmp/index.html"; has_old=true; fi
frontend_changed=false
backend_changed=false
rollback() {
  local code=$?
  trap - ERR
  set +e
  if $backend_changed; then remote "sudo bash /tmp/week5-$GITHUB_SHA.sh rollback $GITHUB_SHA"; fi
  if $frontend_changed; then
    if $has_old; then aws s3 cp "$tmp/index.html" "s3://$BUCKET/index.html" --content-type text/html --cache-control no-cache;
    else aws s3 rm "s3://$BUCKET/index.html"; fi
    invalidate
  fi
  exit "$code"
}
trap rollback ERR
remote "cloud-init status --wait >/dev/null && sudo test -s /etc/week5/api.env"
scp "${ssh_opts[@]}" scripts/host-release.sh "$host:/tmp/week5-$GITHUB_SHA.sh"
docker load -i artifacts/api.tar
docker save "week5-api:$GITHUB_SHA" | gzip -1 | remote 'gunzip | sudo docker load'
remote "sudo bash /tmp/week5-$GITHUB_SHA.sh apply $GITHUB_SHA"
backend_changed=true
aws s3 sync artifacts/web/assets "s3://$BUCKET/assets" --cache-control 'public,max-age=31536000,immutable'
frontend_changed=true
aws s3 cp artifacts/web/index.html "s3://$BUCKET/index.html" --content-type text/html --cache-control no-cache
invalidate
curl -fsS --retry 4 "$SITE_URL/api/health" | jq -e '.status=="OK"'
curl -fsS --retry 4 "$SITE_URL/api/data" | jq -e 'type=="array" and length>0'
curl -fsS "$SITE_URL/" | cmp - artifacts/web/index.html
