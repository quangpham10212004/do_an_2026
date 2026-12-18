#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
region=${AWS_REGION:-ap-southeast-1}
cluster=$(terraform output -raw cluster_name)
definition=$(terraform output -raw bootstrap_task_definition_arn)
subnets=$(terraform output -json private_subnet_ids)
security_group=$(terraform output -raw app_security_group_id)
network_configuration=$(jq -cn --argjson subnets "$subnets" --arg security_group "$security_group" \
  '{awsvpcConfiguration:{subnets:$subnets,securityGroups:[$security_group],assignPublicIp:"DISABLED"}}')

result=$(aws ecs run-task --region "$region" --cluster "$cluster" \
  --task-definition "$definition" --launch-type FARGATE \
  --network-configuration "$network_configuration")
task=$(jq -r '.tasks[0].taskArn // empty' <<<"$result")
if [ -z "$task" ]; then
  jq '.failures' <<<"$result" >&2
  exit 1
fi

printf 'Running database bootstrap task %s\n' "$task"
aws ecs wait tasks-stopped --region "$region" --cluster "$cluster" --tasks "$task"
result=$(aws ecs describe-tasks --region "$region" --cluster "$cluster" --tasks "$task")
if ! jq -e '.tasks[0].containers[] | select(.name == "db-bootstrap") | .exitCode == 0' <<<"$result" >/dev/null; then
  jq '.tasks[0] | {stoppedReason,containers:[.containers[] | {name,exitCode,reason}]}' <<<"$result" >&2
  exit 1
fi

printf 'Database bootstrap completed.\n'
