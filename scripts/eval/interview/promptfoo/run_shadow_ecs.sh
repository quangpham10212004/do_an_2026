#!/usr/bin/env bash
# Run shadow replay in a one-off copy of the active ECS task, with no service rollout.
set -euo pipefail
export AWS_PAGER=""
region=${AWS_REGION:-ap-southeast-1}
cluster=${MENTORHUB_ECS_CLUSTER:-mentorhub}
service=${MENTORHUB_AI_SERVICE:-ai-service}
suite=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
trap 'rm -f "$scratch/service.json" "$scratch/network.json" "$scratch/overrides.json"; rmdir "$scratch"' EXIT

aws ecs describe-services --region "$region" --cluster "$cluster" --services "$service" \
  --query 'services[0].{definition:taskDefinition,network:networkConfiguration,status:status,running:runningCount}' \
  --output json > "$scratch/service.json"
definition=$(python3 - "$scratch" "$suite" "${1:-30}" "${2:-10}" "$service" <<'PY'
import base64
import gzip
import json
import sys
from pathlib import Path

scratch, suite = map(Path, sys.argv[1:3])
days, limit = map(int, sys.argv[3:5])
if not (1 <= days <= 90 and 1 <= limit <= 50):
    raise SystemExit("Use 1–90 days and a limit of 1–50 interviews")
container = sys.argv[5]
service = json.loads((scratch / "service.json").read_text())
if not service or service["status"] != "ACTIVE" or service["running"] < 1:
    raise SystemExit("The target AI service has no running deployment")
payload = [ (suite / name).read_text() for name in ("shadow_replay.py", "rubric-v7.txt")]
encoded = base64.b64encode(gzip.compress(json.dumps(payload).encode())).decode()
launcher = """
import base64, gzip, json, os, runpy, sys, tempfile
from pathlib import Path
script, prompt = json.loads(gzip.decompress(base64.b64decode(sys.argv[1])))
days, limit = sys.argv[2:]
sys.path.insert(0, os.getcwd())
with tempfile.TemporaryDirectory() as tmp:
    launcher = Path(tmp) / "shadow_replay.py"
    candidate = Path(tmp) / "rubric-v7.txt"
    launcher.write_text(script)
    candidate.write_text(prompt)
    sys.argv = [str(launcher), str(candidate), "--days", days, "--limit", limit]
    runpy.run_path(str(launcher), run_name="__main__")
"""
overrides = {"containerOverrides": [{
    "name": container, "command": ["python", "-c", launcher, encoded, str(days), str(limit)],
}]}
raw = json.dumps(overrides, separators=(",", ":"))
if len(raw) > 8192:
    raise SystemExit("Shadow task override exceeds ECS size limit")
(scratch / "overrides.json").write_text(raw)
(scratch / "network.json").write_text(json.dumps(service["network"]))
print(service["definition"])
PY
)

aws ecs run-task --region "$region" --cluster "$cluster" --task-definition "$definition" \
  --launch-type FARGATE --count 1 --started-by interview-v7-shadow \
  --network-configuration "file://$scratch/network.json" --overrides "file://$scratch/overrides.json" \
  --query '{tasks:tasks[].taskArn,failures:failures[].reason}' --output json
