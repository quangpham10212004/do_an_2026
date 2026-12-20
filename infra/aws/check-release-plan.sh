#!/usr/bin/env bash
set -euo pipefail

# Read Terraform's JSON plan from stdin and emit only resource addresses.
blocked=$(jq -r '
  if .errored != false or .complete != true then error("Incomplete Terraform plan") else
    .resource_changes[]?
    | select(.change.actions != ["no-op"] and .change.actions != ["read"])
    | select(
        ( .address == "module.services.aws_ecs_task_definition.bootstrap"
          or (.address | startswith("module.services.aws_ecs_task_definition.app[")) )
          and (.change.actions | IN(["update"], ["delete", "create"], ["create", "delete"]))
        or ( (.address | startswith("module.services.aws_ecs_service.app["))
          and .change.actions == ["update"] )
        | not
      )
    | "\(.address) (\(.change.actions | join(", ")))"
  end
')

if [[ -n "$blocked" ]]; then
  printf 'The plan contains changes outside an ECS release:\n%s\n' "$blocked" >&2
  exit 1
fi

printf 'Terraform plan permits an ECS release.\n'
