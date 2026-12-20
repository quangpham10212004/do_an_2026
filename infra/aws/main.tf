terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.40, < 7"
    }
  }

  backend "s3" {
    encrypt      = true
    use_lockfile = true
  }
}

variable "account_id" {
  description = "AWS account ID expected by the provider."
  type        = string
}

variable "region" {
  type    = string
  default = "ap-southeast-1"
}

variable "name" {
  type    = string
  default = "mentorhub"
}

variable "image_tag" {
  description = "Immutable ECR image tag shared by the release images."
  type        = string
}

variable "enable_services" {
  description = "Start ECS services only after the database bootstrap task exits successfully."
  type        = bool
  default     = false
}

variable "use_fargate_spot" {
  description = "Use lower-cost interruptible capacity for the nine application services."
  type        = bool
  default     = true
}

variable "email_mode" {
  type    = string
  default = "log"
}

variable "smtp_host" {
  description = "SMTP endpoint. Empty uses the SES SMTP endpoint of the region."
  type        = string
  default     = ""
}

variable "email_from" {
  description = "From header. Empty uses no-reply@ at app_domain, the SES identity in email.tf."
  type        = string
  default     = ""
}

variable "app_domain" {
  description = "Custom app hostname served by CloudFront, such as mentorhub.stuffsy.site. Leave empty to use the CloudFront hostname."
  type        = string
  default     = ""
}

variable "jitsi_ami_id" {
  description = "Override the Jitsi AMI. Application releases pass the currently deployed AMI."
  type        = string
  default     = null
}

locals {
  app_host = var.app_domain != "" ? var.app_domain : aws_cloudfront_distribution.app.domain_name
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]

  default_tags {
    tags = {
      Project   = var.name
      ManagedBy = "Terraform"
    }
  }
}

provider "aws" {
  alias               = "edge"
  region              = "us-east-1"
  allowed_account_ids = [var.account_id]

  default_tags {
    tags = {
      Project   = var.name
      ManagedBy = "Terraform"
    }
  }
}

module "foundation" {
  source = "./modules/foundation"
  name   = var.name
}

resource "aws_secretsmanager_secret" "app" {
  name                    = "${var.name}/app"
  description             = "MentorHub application runtime settings"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "jitsi" {
  name                    = "${var.name}/jitsi"
  description             = "MentorHub room token signing key"
  recovery_window_in_days = 7
}

module "jitsi" {
  source            = "./modules/jitsi"
  name              = var.name
  ami_id            = var.jitsi_ami_id
  region            = var.region
  public_subnet_id  = module.foundation.public_subnet_ids[0]
  security_group_id = module.foundation.jitsi_security_group_id
  app_secret_arn    = aws_secretsmanager_secret.jitsi.arn
}

module "services" {
  source                    = "./modules/services"
  name                      = var.name
  region                    = var.region
  vpc_id                    = module.foundation.vpc_id
  private_subnet_ids        = module.foundation.private_subnet_ids
  app_security_group_id     = module.foundation.app_security_group_id
  db_address                = module.foundation.db_address
  db_master_secret_arn      = module.foundation.db_master_secret_arn
  redis_address             = module.foundation.redis_address
  bucket_name               = module.foundation.bucket_name
  bucket_arn                = module.foundation.bucket_arn
  repository_urls           = module.foundation.repository_urls
  image_tag                 = var.image_tag
  frontend_url              = "https://${local.app_host}"
  frontend_target_group_arn = aws_lb_target_group.frontend.arn
  app_secret_arn            = aws_secretsmanager_secret.app.arn
  jitsi_secret_arn          = aws_secretsmanager_secret.jitsi.arn
  jitsi_public_domain       = module.jitsi.public_domain
  email_mode                = var.email_mode
  smtp_host                 = local.smtp_host
  email_from                = local.email_from
  enable_services           = var.enable_services
  use_fargate_spot          = var.use_fargate_spot

  depends_on = [aws_lb_listener.frontend]
}

output "app_url" {
  value = "https://${local.app_host}"
}

output "cloudfront_domain" {
  value = aws_cloudfront_distribution.app.domain_name
}

output "app_domain_dns_records" {
  description = "DNS-only records to create at the DNS host of app_domain."
  value = var.app_domain == "" ? [] : concat(
    [for option in aws_acm_certificate.app[0].domain_validation_options : {
      name  = option.resource_record_name
      type  = option.resource_record_type
      value = option.resource_record_value
    }],
    [{
      name  = "${var.app_domain}."
      type  = "CNAME"
      value = "${aws_cloudfront_distribution.app.domain_name}."
    }]
  )
}

output "distribution_id" {
  value = aws_cloudfront_distribution.app.id
}

output "app_secret_arn" {
  value = aws_secretsmanager_secret.app.arn
}

output "jitsi_url" {
  value = "https://${module.jitsi.public_domain}"
}

output "jitsi_instance_id" {
  value = module.jitsi.instance_id
}

output "repository_urls" {
  value = module.foundation.repository_urls
}

output "cluster_name" {
  value = module.services.cluster_name
}

output "bootstrap_task_definition_arn" {
  value = module.services.bootstrap_task_definition_arn
}

output "bootstrap_log_group" {
  value = module.services.bootstrap_log_group
}

output "service_names" {
  value = module.services.service_names
}

output "private_subnet_ids" {
  value = module.foundation.private_subnet_ids
}

output "app_security_group_id" {
  value = module.foundation.app_security_group_id
}
