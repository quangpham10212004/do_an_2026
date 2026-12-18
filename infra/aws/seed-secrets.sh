#!/usr/bin/env bash
set -euo pipefail

name=${MENTORHUB_NAME:-mentorhub}
region=${AWS_REGION:-ap-southeast-1}

seed_secret() {
  local secret_id="$name/$1"
  local versions
  versions=$(aws secretsmanager describe-secret --region "$region" --secret-id "$secret_id" \
    --query 'length(keys(VersionIdsToStages || `{}`))' --output text)
  if [ "$versions" != 0 ]; then
    printf '%s already has a value\n' "$secret_id"
    return
  fi

  python3 - "$1" <<'PY' | aws secretsmanager put-secret-value --region "$region" \
    --secret-id "$secret_id" --secret-string file:///dev/stdin --query VersionId --output text
import json
import secrets
import sys

if sys.argv[1] == "jitsi":
    values = {"JITSI_JWT_SECRET": secrets.token_hex(32)}
else:
    values = {
        key: secrets.token_hex(32)
        for key in (
            "JWT_SECRET",
            "INTERNAL_API_KEY",
            "GATEWAY_PROXY_SECRET",
            "DB_APP_PASSWORD",
            "DB_MATCHING_READER_PASSWORD",
        )
    }
    values["ADMIN_PASSWORD"] = "Mh!9" + secrets.token_urlsafe(32)
    for key in (
        "OPENAI_API_KEY",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "MOMO_PARTNER_CODE",
        "MOMO_ACCESS_KEY",
        "MOMO_SECRET_KEY",
    ):
        values[key] = ""
print(json.dumps(values))
PY
}

seed_secret app
seed_secret jitsi
