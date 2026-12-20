data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

resource "aws_ecs_cluster" "app" {
  name = var.name
}

resource "aws_ecs_cluster_capacity_providers" "app" {
  cluster_name       = aws_ecs_cluster.app.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]
}

resource "aws_service_discovery_http_namespace" "app" {
  name        = var.name
  description = "Service Connect namespace for ${var.name} in ${var.vpc_id}"
}

resource "aws_cloudwatch_log_group" "app" {
  for_each = local.ports

  name              = "/ecs/${var.name}/${each.key}"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "bootstrap" {
  name              = "/ecs/${var.name}/${local.bootstrap_name}"
  retention_in_days = 7
}

locals {
  log_configuration = {
    for service, group in aws_cloudwatch_log_group.app : service => {
      logDriver = "awslogs"
      options = {
        awslogs-group         = group.name
        awslogs-region        = var.region
        awslogs-stream-prefix = service
      }
    }
  }

  repository_arns = {
    for service, url in var.repository_urls :
    service => "arn:${data.aws_partition.current.partition}:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${trimprefix(url, "${split("/", url)[0]}/")}"
  }

  execution_permissions = {
    app = {
      secrets      = [var.app_secret_arn, var.jitsi_secret_arn]
      repositories = [for service in keys(local.ports) : local.repository_arns[service]]
      logs         = [for group in aws_cloudwatch_log_group.app : "${trimsuffix(group.arn, ":*")}:log-stream:*"]
    }
    bootstrap = {
      secrets      = [var.app_secret_arn, var.db_master_secret_arn]
      repositories = [local.repository_arns[local.bootstrap_name]]
      logs         = ["${trimsuffix(aws_cloudwatch_log_group.bootstrap.arn, ":*")}:log-stream:*"]
    }
  }

  ecs_assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Condition = {
        StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id }
        ArnLike = {
          "aws:SourceArn" = "arn:${data.aws_partition.current.partition}:ecs:${var.region}:${data.aws_caller_identity.current.account_id}:*"
        }
      }
    }]
  })
}

resource "aws_iam_role" "execution" {
  for_each = local.execution_permissions

  name               = "${var.name}-${each.key}-execution"
  assume_role_policy = local.ecs_assume_role_policy
}

resource "aws_iam_role_policy" "execution" {
  for_each = local.execution_permissions

  name = "ecs-execution"
  role = aws_iam_role.execution[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = each.value.repositories
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = each.value.logs
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = each.value.secrets
      },
    ]
  })
}

resource "aws_iam_role" "object_storage" {
  name               = "${var.name}-object-storage"
  assume_role_policy = local.ecs_assume_role_policy
}

resource "aws_iam_role_policy" "object_storage" {
  name = "object-storage"
  role = aws_iam_role.object_storage.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = var.bucket_arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]
        Resource = "${var.bucket_arn}/*"
      },
    ]
  })
}

resource "aws_ecs_task_definition" "app" {
  for_each = local.ports

  family                   = "${var.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = local.resources[each.key].cpu
  memory                   = local.resources[each.key].memory
  execution_role_arn       = aws_iam_role.execution["app"].arn
  task_role_arn            = contains(local.storage_services, each.key) ? aws_iam_role.object_storage.arn : null
  skip_destroy             = true

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([merge(
    {
      name        = each.key
      image       = "${var.repository_urls[each.key]}:${var.image_tag}"
      essential   = true
      stopTimeout = 90
      portMappings = [{
        name          = each.key
        containerPort = each.value
        protocol      = "tcp"
        appProtocol   = "http"
      }]
      environment = [
        for name, value in merge(
          local.common_environment,
          local.service_environment[each.key],
          contains(local.storage_services, each.key) ? local.storage_environment : {},
          contains(keys(local.java_databases), each.key) ? {
            DB_USER                                  = "mentorhub_app"
            JAVA_TOOL_OPTIONS                        = "-Xms64m -Xmx384m"
            SPRING_PROFILES_ACTIVE                   = "prod"
            SPRING_DATASOURCE_URL                    = "jdbc:postgresql://${var.db_address}:5432/${local.java_databases[each.key]}?sslmode=require"
            SPRING_DATASOURCE_HIKARI_MINIMUMIDLE     = "1"
            SPRING_DATASOURCE_HIKARI_MAXIMUMPOOLSIZE = "4"
          } : {}
        ) : { name = name, value = value }
      ]
      secrets = [
        for name, key in merge(
          each.key == "frontend" ? {} : {
            JWT_SECRET       = "JWT_SECRET"
            INTERNAL_API_KEY = "INTERNAL_API_KEY"
          },
          contains(keys(local.java_databases), each.key) ? { DB_PASSWORD = "DB_APP_PASSWORD" } : {},
          local.service_secrets[each.key]
          ) : {
          name      = name
          valueFrom = "${key == "JITSI_JWT_SECRET" ? var.jitsi_secret_arn : var.app_secret_arn}:${key}::"
        }
      ]
      healthCheck = {
        command     = ["CMD-SHELL", local.health_commands[each.key]]
        interval    = 15
        timeout     = 5
        retries     = 5
        startPeriod = local.resources[each.key].start_period
      }
      logConfiguration = local.log_configuration[each.key]
    },
    contains(keys(local.commands), each.key) ? { command = local.commands[each.key] } : {}
  )])

  lifecycle {
    create_before_destroy = true

    precondition {
      condition     = each.key != "auth-service" || var.email_mode != "smtp" || (var.smtp_host != "" && var.email_from != "")
      error_message = "SMTP mode requires smtp_host and email_from."
    }
  }

  depends_on = [aws_iam_role_policy.execution, aws_iam_role_policy.object_storage]
}

resource "aws_ecs_task_definition" "bootstrap" {
  family                   = "${var.name}-${local.bootstrap_name}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution["bootstrap"].arn
  skip_destroy             = true

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([{
    name        = local.bootstrap_name
    image       = "${var.repository_urls[local.bootstrap_name]}:${var.image_tag}"
    essential   = true
    environment = [{ name = "DB_HOST", value = var.db_address }]
    secrets = [
      { name = "DB_MASTER_USERNAME", valueFrom = "${var.db_master_secret_arn}:username::" },
      { name = "DB_MASTER_PASSWORD", valueFrom = "${var.db_master_secret_arn}:password::" },
      { name = "DB_APP_PASSWORD", valueFrom = "${var.app_secret_arn}:DB_APP_PASSWORD::" },
      { name = "DB_MATCHING_READER_PASSWORD", valueFrom = "${var.app_secret_arn}:DB_MATCHING_READER_PASSWORD::" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.bootstrap.name
        awslogs-region        = var.region
        awslogs-stream-prefix = local.bootstrap_name
      }
    }
  }])

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [aws_iam_role_policy.execution]
}

resource "aws_ecs_service" "app" {
  for_each = var.enable_services ? local.ports : {}

  name                               = each.key
  cluster                            = aws_ecs_cluster.app.arn
  task_definition                    = aws_ecs_task_definition.app[each.key].arn
  desired_count                      = 1
  platform_version                   = "1.4.0"
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  health_check_grace_period_seconds  = each.key == "frontend" ? local.resources[each.key].start_period : null

  capacity_provider_strategy {
    capacity_provider = var.use_fargate_spot ? "FARGATE_SPOT" : "FARGATE"
    weight            = 1
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [var.app_security_group_id]
    assign_public_ip = false
  }

  service_connect_configuration {
    enabled   = true
    namespace = aws_service_discovery_http_namespace.app.arn

    log_configuration {
      log_driver = "awslogs"
      options = merge(local.log_configuration[each.key].options, {
        awslogs-stream-prefix = "service-connect"
      })
    }

    dynamic "service" {
      for_each = each.key == "frontend" ? [] : [each.value]
      content {
        port_name      = each.key
        discovery_name = each.key

        client_alias {
          dns_name = each.key
          port     = service.value
        }

        timeout {
          per_request_timeout_seconds = 120
        }
      }
    }
  }

  dynamic "load_balancer" {
    for_each = each.key == "frontend" ? [var.frontend_target_group_arn] : []
    content {
      target_group_arn = load_balancer.value
      container_name   = each.key
      container_port   = each.value
    }
  }

  depends_on = [aws_ecs_cluster_capacity_providers.app]
}

resource "aws_cloudwatch_metric_alarm" "resource_utilization" {
  for_each = var.enable_services ? {
    for pair in setproduct(["frontend", "gateway-service"], ["CPUUtilization", "MemoryUtilization"]) :
    "${pair[0]}-${pair[1]}" => { service = pair[0], metric = pair[1] }
  } : {}

  alarm_name          = "${var.name}-${each.key}"
  alarm_description   = "${each.value.service} average ${each.value.metric} has exceeded 85%."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = each.value.metric
  namespace           = "AWS/ECS"
  period              = 60
  statistic           = "Average"
  threshold           = 85
  treat_missing_data  = "notBreaching"

  dimensions = {
    ClusterName = aws_ecs_cluster.app.name
    ServiceName = aws_ecs_service.app[each.value.service].name
  }
}
