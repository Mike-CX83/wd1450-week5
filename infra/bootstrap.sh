#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y docker.io awscli curl ca-certificates
systemctl enable --now docker
install -d -m 0755 /etc/week5
curl --fail --retry 4 https://truststore.pki.rds.amazonaws.com/us-east-2/us-east-2-bundle.pem -o /etc/week5/rds.pem
umask 077
{
  echo 'DB_HOST=@DB_HOST@'
  echo 'DB_NAME=cloudlab'
  echo 'DB_USER=labreader'
  echo 'DB_CA=/run/certs/rds.pem'
  for pair in 'DB_PASSWORD @PASS_PARAM@' 'ORIGIN_TOKEN @ORIGIN_PARAM@'; do
    read -r name parameter <<< "$pair"
    value=$(aws ssm get-parameter --region us-east-2 --with-decryption --name "$parameter" --query Parameter.Value --output text)
    printf '%s=%s\n' "$name" "$value"
  done
} > /etc/week5/api.env
echo '@LOG_GROUP@' > /etc/week5/log-group
umask 022
curl --fail --retry 4 https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb -o /tmp/week5-agent.deb
dpkg -i /tmp/week5-agent.deb
cat >/opt/aws/amazon-cloudwatch-agent/etc/week5.json <<'JSON'
{"metrics":{"namespace":"WD1450/Host","append_dimensions":{"InstanceId":"${aws:InstanceId}"},"aggregation_dimensions":[["InstanceId"]],"metrics_collected":{"mem":{"measurement":["used_percent"]},"disk":{"measurement":["used_percent"],"resources":["/"],"drop_device":true}}}}
JSON
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/opt/aws/amazon-cloudwatch-agent/etc/week5.json
