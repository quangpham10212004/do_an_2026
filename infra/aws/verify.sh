#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
region=${AWS_REGION:-ap-southeast-1}
expected_tag=${1:-}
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

if [[ -n "$expected_tag" ]]; then
  task_definitions=$(aws ecs describe-services --cluster "$cluster" --region "$region" \
    --services "${services[@]}" --query 'services[].taskDefinition' --output json)
  if [[ $(jq 'length' <<< "$task_definitions") -ne ${#services[@]} ]]; then
    printf 'Unable to verify all ECS services\n' >&2
    exit 1
  fi
  while IFS= read -r task_definition; do
    image=$(aws ecs describe-task-definition --region "$region" --task-definition "$task_definition" \
      --query 'taskDefinition.containerDefinitions[0].image' --output text)
    if [[ "${image##*:}" != "$expected_tag" ]]; then
      printf 'Expected %s, found %s on %s\n' "$expected_tag" "$image" "$task_definition" >&2
      exit 1
    fi
    printf '%s is running %s\n' "${task_definition##*/}" "$expected_tag"
  done < <(jq -r '.[]' <<< "$task_definitions")
fi

aws cloudfront wait distribution-deployed --id "$distribution"

for path in / /api/profile/mentors '/api/learning/blog/posts?size=1'; do
  curl --fail --silent --show-error --max-time 30 --output /dev/null \
    --write-out '%{http_code} %{url_effective}\n' "${app}${path}"
done

curl --fail --silent --show-error --max-time 30 --output /dev/null \
  --write-out '%{http_code} %{url_effective}\n' "$jitsi/external_api.js"
