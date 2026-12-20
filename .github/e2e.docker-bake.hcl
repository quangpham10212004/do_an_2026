# CI e2e only: give each compose service the image name `docker compose up` looks for and its own
# GitHub Actions layer cache (a shared scope would let each image overwrite the others' cache).
target "e2e" {
  name   = svc
  matrix = {
    svc = ["ai-service", "auth-service", "frontend", "gateway-service", "learning-service",
      "matching-service", "mentoring-service", "payment-service", "profile-service"]
  }
  tags       = ["do_an_2026-${svc}"]
  cache-from = ["type=gha,scope=e2e-${svc}"]
  cache-to   = ["type=gha,scope=e2e-${svc},mode=max,ignore-error=true"]
}
