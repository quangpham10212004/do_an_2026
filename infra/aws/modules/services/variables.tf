variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "app_security_group_id" {
  type = string
}

variable "db_address" {
  type = string
}

variable "db_master_secret_arn" {
  type = string
}

variable "redis_address" {
  type = string
}

variable "bucket_name" {
  type = string
}

variable "bucket_arn" {
  type = string
}

variable "repository_urls" {
  type = map(string)
}

variable "image_tag" {
  type = string
}

variable "frontend_url" {
  type = string
}

variable "frontend_target_group_arn" {
  type = string
}

variable "app_secret_arn" {
  type = string
}

variable "jitsi_secret_arn" {
  type = string
}

variable "jitsi_public_domain" {
  description = "Jitsi public hostname, or an empty string while Jitsi is disabled."
  type        = string
}

variable "email_mode" {
  type    = string
  default = "log"

  validation {
    condition     = contains(["log", "smtp"], var.email_mode)
    error_message = "email_mode must be log or smtp."
  }
}

variable "smtp_host" {
  type    = string
  default = ""
}

variable "email_from" {
  type    = string
  default = ""
}

variable "enable_services" {
  description = "Start the application services after running the database bootstrap task."
  type        = bool
  default     = false
}

variable "use_fargate_spot" {
  description = "Run the application services on interruptible Fargate Spot capacity."
  type        = bool
  default     = true
}
