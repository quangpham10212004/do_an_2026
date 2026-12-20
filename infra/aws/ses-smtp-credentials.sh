#!/usr/bin/env bash
set -euo pipefail

# Create an access key for the SES SMTP user from email.tf, convert it to SES SMTP credentials
# and store them as SMTP_USERNAME / SMTP_PASSWORD in the app secret. Nothing secret is printed.
# Afterwards force a new deployment of auth-service, then delete the user's older keys.

name=${MENTORHUB_NAME:-mentorhub}
region=${AWS_REGION:-ap-southeast-1}

python3 - "$name" "$region" <<'PY'
import base64
import hashlib
import hmac
import json
import subprocess
import sys

name, region = sys.argv[1:]
user = f"{name}-ses-smtp"
secret_id = f"{name}/app"


def aws(*args, stdin=None):
    out = subprocess.run(["aws", "--region", region, "--output", "json", *args],
                         input=stdin, capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(out.stderr.strip())
    return json.loads(out.stdout) if out.stdout.strip() else {}


def smtp_password(secret_access_key):
    # https://docs.aws.amazon.com/ses/latest/dg/smtp-credentials.html
    def sign(key, msg):
        return hmac.new(key, msg.encode(), hashlib.sha256).digest()

    signature = sign(("AWS4" + secret_access_key).encode(), "11111111")
    for part in (region, "ses", "aws4_request", "SendRawEmail"):
        signature = sign(signature, part)
    return base64.b64encode(bytes([0x04]) + signature).decode()


older = [k["AccessKeyId"] for k in aws("iam", "list-access-keys", "--user-name", user)["AccessKeyMetadata"]]
if len(older) >= 2:
    sys.exit(f"{user} already has two access keys. Delete the unused one first.")

values = json.loads(aws("secretsmanager", "get-secret-value", "--secret-id", secret_id)["SecretString"])
key = aws("iam", "create-access-key", "--user-name", user)["AccessKey"]
values["SMTP_USERNAME"] = key["AccessKeyId"]
values["SMTP_PASSWORD"] = smtp_password(key["SecretAccessKey"])
aws("secretsmanager", "put-secret-value", "--secret-id", secret_id,
    "--secret-string", "file:///dev/stdin", stdin=json.dumps(values))

print(f"Stored SMTP credentials for {user} in {secret_id}.")
if older:
    print("After auth-service is redeployed, delete the previous key:", ", ".join(older))
PY
