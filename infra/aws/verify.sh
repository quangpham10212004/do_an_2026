#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
region=${AWS_REGION:-ap-southeast-1}
cluster=$(terraform output -raw cluster_name)
distribution=$(terraform output -raw distribution_id)
app=$(terraform output -raw app_url)
jitsi=$(terraform output -raw jitsi_url)
services=()
while IFS= read -r service; do
  services+=("$service")
done < <(terraform output -json service_names | jq -r '.[]')

if [ "${#services[@]}" -ne 9 ]; then
  printf 'Expected nine ECS services, found %s\n' "${#services[@]}" >&2
  exit 1
fi

aws ecs wait services-stable --cluster "$cluster" --region "$region" --services "${services[@]}"
aws cloudfront wait distribution-deployed --id "$distribution"

for path in / /api/profile/mentors '/api/learning/blog/posts?size=1'; do
  curl --fail --silent --show-error --max-time 30 --output /dev/null \
    --write-out '%{http_code} %{url_effective}\n' "${app}${path}"
done

curl --fail --silent --show-error --max-time 30 --output /dev/null \
  --write-out '%{http_code} %{url_effective}\n' "$jitsi/external_api.js"
