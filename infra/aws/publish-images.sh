#!/usr/bin/env bash
set -euo pipefail

image_tag=${1:?Usage: publish-images.sh IMAGE_TAG [service ...]}
name=${MENTORHUB_NAME:-mentorhub}
region=${AWS_REGION:-ap-southeast-1}
shift

if [ "$#" -eq 0 ]; then
  set -- frontend gateway-service auth-service profile-service mentoring-service \
    payment-service learning-service matching-service ai-service db-bootstrap
fi

cd "$(dirname "$0")/../.."
account_id=$(aws sts get-caller-identity --region "$region" --query Account --output text)
registry="$account_id.dkr.ecr.$region.amazonaws.com"

aws ecr get-login-password --region "$region" |
  docker login --username AWS --password-stdin "$registry"

for service in "$@"; do
  case "$service" in
    frontend|gateway-service|auth-service|profile-service|mentoring-service|payment-service|learning-service|matching-service|ai-service)
      context=$service
      ;;
    db-bootstrap)
      context=infra/aws/bootstrap
      ;;
    *)
      printf 'Unknown MentorHub service: %s\n' "$service" >&2
      exit 2
      ;;
  esac

  repository="$name/$service"
  image_digest=$(aws ecr batch-get-image --region "$region" \
    --repository-name "$repository" --image-ids "imageTag=$image_tag" \
    --query 'images[0].imageId.imageDigest' --output text)
  if [ "$image_digest" != "None" ]; then
    printf '%s:%s already published (%s)\n' "$repository" "$image_tag" "$image_digest"
    continue
  fi

  docker buildx build --platform linux/arm64 --push \
    --tag "$registry/$repository:$image_tag" "$context"
done
