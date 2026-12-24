locals {
  ports = {
    frontend            = 3000
    "gateway-service"   = 8080
    "auth-service"      = 8081
    "profile-service"   = 8082
    "mentoring-service" = 8083
    "payment-service"   = 8084
    "learning-service"  = 8085
    "matching-service"  = 8090
    "ai-service"        = 8091
  }

  java_databases = {
    "auth-service"      = "auth_db"
    "profile-service"   = "profile_db"
    "mentoring-service" = "mentoring_db"
    "payment-service"   = "payment_db"
    "learning-service"  = "learning_db"
  }

  storage_services = toset(["profile-service", "mentoring-service", "learning-service", "ai-service"])

  upstream_urls = {
    for service, port in local.ports :
    "${upper(replace(service, "-", "_"))}_URL" => "http://${service}:${port}"
    if service != "frontend" && service != "gateway-service"
  }

  storage_environment = {
    S3_ENABLED = "true"
    S3_REGION  = var.region
    S3_BUCKET  = var.bucket_name
  }

  redis_environment = {
    REDIS_HOST                    = var.redis_address
    REDIS_PORT                    = "6379"
    REDIS_TLS                     = "true"
    SPRING_DATA_REDIS_SSL_ENABLED = "true"
  }

  common_environment = {
    APP_ENV = "prod"
    TZ      = "Asia/Ho_Chi_Minh"
  }

  service_environment = {
    frontend = {
      GATEWAY_URL        = "http://gateway-service:8080"
      TRUSTED_PROXY_HOPS = "2"
      # Fargate sets HOSTNAME to the task hostname, which stops Next.js from
      # listening on loopback and fails the container health check.
      HOSTNAME = "0.0.0.0"
    }

    "gateway-service" = merge(local.upstream_urls, local.redis_environment)

    "auth-service" = merge(
      local.redis_environment,
      {
        PAYMENT_SERVICE_URL       = local.upstream_urls.PAYMENT_SERVICE_URL
        MENTORING_SERVICE_URL     = local.upstream_urls.MENTORING_SERVICE_URL
        PROFILE_SERVICE_URL       = local.upstream_urls.PROFILE_SERVICE_URL
        MATCHING_SERVICE_URL      = local.upstream_urls.MATCHING_SERVICE_URL
        FRONTEND_URL              = var.frontend_url
        EXPOSE_VERIFICATION_TOKEN = "false"
        EMAIL_MODE                = var.email_mode
        ADMIN_EMAIL               = "admin@mmp.local"
      },
      var.email_mode == "smtp" ? {
        EMAIL_FROM                                               = var.email_from
        SMTP_HOST                                                = var.smtp_host
        SMTP_PORT                                                = "587"
        SPRING_MAIL_PROPERTIES_MAIL_SMTP_AUTH                    = "true"
        SPRING_MAIL_PROPERTIES_MAIL_SMTP_STARTTLS_ENABLE         = "true"
        SPRING_MAIL_PROPERTIES_MAIL_SMTP_STARTTLS_REQUIRED       = "true"
        SPRING_MAIL_PROPERTIES_MAIL_SMTP_SSL_CHECKSERVERIDENTITY = "true"
      } : {},
      var.jitsi_public_domain == "" ? {} : {
        JITSI_HEALTH_URL = "https://${var.jitsi_public_domain}/external_api.js"
      }
    )

    "profile-service" = {
      AI_SERVICE_URL        = local.upstream_urls.AI_SERVICE_URL
      MATCHING_SERVICE_URL  = local.upstream_urls.MATCHING_SERVICE_URL
      MENTORING_SERVICE_URL = local.upstream_urls.MENTORING_SERVICE_URL
      AUTH_SERVICE_URL      = local.upstream_urls.AUTH_SERVICE_URL
      FRONTEND_URL          = var.frontend_url
    }

    "mentoring-service" = merge(
      {
        PROFILE_SERVICE_URL  = local.upstream_urls.PROFILE_SERVICE_URL
        PAYMENT_SERVICE_URL  = local.upstream_urls.PAYMENT_SERVICE_URL
        MATCHING_SERVICE_URL = local.upstream_urls.MATCHING_SERVICE_URL
        AUTH_SERVICE_URL     = local.upstream_urls.AUTH_SERVICE_URL
      },
      var.jitsi_public_domain == "" ? {} : {
        JITSI_PUBLIC_DOMAIN = var.jitsi_public_domain
        JITSI_XMPP_DOMAIN   = "meet.jitsi"
        JITSI_APP_ID        = "mentorhub"
      }
    )

    "payment-service" = {
      MENTORING_SERVICE_URL = local.upstream_urls.MENTORING_SERVICE_URL
      AUTH_SERVICE_URL      = local.upstream_urls.AUTH_SERVICE_URL
      PROFILE_SERVICE_URL   = local.upstream_urls.PROFILE_SERVICE_URL
      FRONTEND_URL          = var.frontend_url
    }

    "learning-service" = {
      PROFILE_SERVICE_URL   = local.upstream_urls.PROFILE_SERVICE_URL
      MENTORING_SERVICE_URL = local.upstream_urls.MENTORING_SERVICE_URL
    }

    "matching-service" = {
      DB_HOST       = var.db_address
      PRELOAD_MODEL = "true"
    }

    "ai-service" = {
      DB_HOST                  = var.db_address
      PROFILE_SERVICE_URL      = local.upstream_urls.PROFILE_SERVICE_URL
      MENTORING_SERVICE_URL    = local.upstream_urls.MENTORING_SERVICE_URL
      AUTH_SERVICE_URL         = local.upstream_urls.AUTH_SERVICE_URL
      CV_STORAGE_DIR           = "/data/cv"
      OPENAI_TEXT_MODEL        = "gpt-6-sol"
      OPENAI_FAST_TEXT_MODEL   = "gpt-6-sol"
      VERIFICATION_STORAGE_DIR = "/data/verification"
    }
  }

  service_secrets = {
    frontend = {
      GATEWAY_PROXY_SECRET = "GATEWAY_PROXY_SECRET"
    }

    "gateway-service" = {
      GATEWAY_PROXY_SECRET = "GATEWAY_PROXY_SECRET"
    }

    "auth-service" = merge(
      { ADMIN_PASSWORD = "ADMIN_PASSWORD" },
      var.email_mode == "smtp" ? {
        SPRING_MAIL_USERNAME = "SMTP_USERNAME"
        SPRING_MAIL_PASSWORD = "SMTP_PASSWORD"
      } : {}
    )

    "profile-service"   = {}
    "mentoring-service" = { JITSI_JWT_SECRET = "JITSI_JWT_SECRET" }
    "payment-service" = {
      MOMO_PARTNER_CODE = "MOMO_PARTNER_CODE"
      MOMO_ACCESS_KEY   = "MOMO_ACCESS_KEY"
      MOMO_SECRET_KEY   = "MOMO_SECRET_KEY"
    }
    "learning-service" = {}

    "matching-service" = {
      DB_APP_PASSWORD             = "DB_APP_PASSWORD"
      DB_MATCHING_READER_PASSWORD = "DB_MATCHING_READER_PASSWORD"
    }

    "ai-service" = {
      DB_APP_PASSWORD = "DB_APP_PASSWORD"
      OPENAI_API_KEY  = "OPENAI_API_KEY"
    }
  }

  # ECS injects password fields at startup. The DB passwords are generated as hex
  # so embedding them in a DSN needs no escaping.
  commands = {
    "ai-service" = [
      "sh", "-ec",
      <<-SHELL
      export AI_DB_URL="postgresql://mentorhub_app:$DB_APP_PASSWORD@$DB_HOST:5432/ai_db?sslmode=require"
      exec uvicorn app.main:app --host 0.0.0.0 --port 8091
      SHELL
    ]
    "matching-service" = [
      "sh", "-ec",
      <<-SHELL
      export MATCHING_DB_URL="postgresql://mentorhub_app:$DB_APP_PASSWORD@$DB_HOST:5432/matching_db?sslmode=require"
      export PROFILE_DB_URL="postgresql://matching_reader:$DB_MATCHING_READER_PASSWORD@$DB_HOST:5432/profile_db?sslmode=require"
      exec uvicorn app.main:app --host 0.0.0.0 --port 8090
      SHELL
    ]
  }

  resources = {
    frontend            = { cpu = 256, memory = 1024, start_period = 60 }
    "gateway-service"   = { cpu = 256, memory = 1024, start_period = 60 }
    "auth-service"      = { cpu = 512, memory = 1024, start_period = 180 }
    "profile-service"   = { cpu = 512, memory = 1024, start_period = 180 }
    "mentoring-service" = { cpu = 512, memory = 1024, start_period = 180 }
    "payment-service"   = { cpu = 512, memory = 1024, start_period = 180 }
    "learning-service"  = { cpu = 512, memory = 1024, start_period = 180 }
    "matching-service"  = { cpu = 512, memory = 2048, start_period = 240 }
    "ai-service"        = { cpu = 256, memory = 1024, start_period = 120 }
  }

  health_commands = {
    for service, port in local.ports : service => (
      service == "frontend" ?
      "node -e 'fetch(\"http://127.0.0.1:${port}/\", {redirect:\"manual\"}).then(response => process.exit(response.status < 400 ? 0 : 1)).catch(() => process.exit(1))'" :
      contains(keys(local.java_databases), service) ?
      "wget -qO /dev/null http://127.0.0.1:${port}/health" :
      "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:${port}/health', timeout=4)\""
    )
  }

  bootstrap_name = "db-bootstrap"
}
