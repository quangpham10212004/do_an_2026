terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

variable "name" { type = string }
variable "region" { type = string }
variable "public_subnet_id" { type = string }
variable "security_group_id" { type = string }
variable "app_secret_arn" { type = string }
variable "ami_id" { type = string }

data "aws_partition" "current" {}

data "aws_ssm_parameter" "al2023_arm64" {
  count = var.ami_id == null ? 1 : 0
  name  = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_iam_role" "instance" {
  name = "${var.name}-jitsi"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "jwt_secret" {
  name = "read-jitsi-jwt-secret"
  role = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = var.app_secret_arn
    }]
  })
}

resource "aws_iam_instance_profile" "instance" {
  name = aws_iam_role.instance.name
  role = aws_iam_role.instance.name
}

resource "aws_eip" "public" {
  domain = "vpc"
  tags   = { Name = "${var.name}-jitsi" }
}

resource "aws_instance" "jitsi" {
  ami                         = var.ami_id != null ? var.ami_id : nonsensitive(data.aws_ssm_parameter.al2023_arm64[0].value)
  instance_type               = "t4g.small"
  subnet_id                   = var.public_subnet_id
  vpc_security_group_ids      = [var.security_group_id]
  associate_public_ip_address = true
  iam_instance_profile        = aws_iam_instance_profile.instance.name
  user_data_replace_on_change = true
  user_data = templatefile("${path.module}/user-data.sh.tftpl", {
    public_ip      = aws_eip.public.public_ip
    region         = var.region
    app_secret_arn = var.app_secret_arn
  })

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  credit_specification {
    cpu_credits = "standard"
  }

  root_block_device {
    encrypted   = true
    volume_size = 16
    volume_type = "gp3"
  }

  tags = { Name = "${var.name}-jitsi" }

  depends_on = [aws_iam_role_policy.jwt_secret, aws_iam_role_policy_attachment.ssm]
}

resource "aws_eip_association" "jitsi" {
  allocation_id = aws_eip.public.id
  instance_id   = aws_instance.jitsi.id
}

output "public_domain" {
  value      = aws_eip.public.public_ip
  depends_on = [aws_eip_association.jitsi]
}

output "instance_id" {
  value = aws_instance.jitsi.id
}
