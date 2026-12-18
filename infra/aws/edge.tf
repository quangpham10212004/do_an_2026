data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_vpc_security_group_ingress_rule" "cloudfront" {
  security_group_id = module.foundation.alb_security_group_id
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  description       = "CloudFront origin-facing IPv4 addresses"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

resource "aws_lb" "app" {
  name               = "${var.name}-frontend"
  internal           = true
  load_balancer_type = "application"
  subnets            = module.foundation.private_subnet_ids
  security_groups    = [module.foundation.alb_security_group_id]
  idle_timeout       = 120
}

resource "aws_lb_target_group" "frontend" {
  name        = "${var.name}-frontend"
  vpc_id      = module.foundation.vpc_id
  port        = 3000
  protocol    = "HTTP"
  target_type = "ip"

  health_check {
    path                = "/"
    matcher             = "200-399"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "frontend" {
  load_balancer_arn = aws_lb.app.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.frontend.arn
  }
}

resource "aws_cloudwatch_metric_alarm" "frontend_unavailable" {
  count = var.enable_services ? 1 : 0

  alarm_name          = "${var.name}-no-healthy-frontend"
  alarm_description   = "The MentorHub load balancer has no healthy frontend target."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  statistic           = "Maximum"
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  period              = 60
  evaluation_periods  = 3
  treat_missing_data  = "breaching"

  dimensions = {
    LoadBalancer = aws_lb.app.arn_suffix
    TargetGroup  = aws_lb_target_group.frontend.arn_suffix
  }
}

resource "aws_cloudfront_vpc_origin" "app" {
  provider = aws.edge

  vpc_origin_endpoint_config {
    name                   = "${var.name}-frontend"
    arn                    = aws_lb.app.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"

    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }

  depends_on = [aws_lb_listener.frontend, aws_vpc_security_group_ingress_rule.cloudfront]
}

resource "aws_wafv2_web_acl" "app" {
  provider = aws.edge
  name     = "${var.name}-edge"
  scope    = "CLOUDFRONT"

  default_action {
    allow {}
  }

  rule {
    name     = "AWSIPReputation"
    priority = 1

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesAmazonIpReputationList"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.name}-ip-reputation"
      sampled_requests_enabled   = false
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${var.name}-edge"
    sampled_requests_enabled   = false
  }
}

data "aws_cloudfront_cache_policy" "disabled" {
  provider = aws.edge
  name     = "Managed-CachingDisabled"
}

data "aws_cloudfront_cache_policy" "static" {
  provider = aws.edge
  name     = "Managed-CachingOptimized"
}

data "aws_cloudfront_origin_request_policy" "viewer" {
  provider = aws.edge
  name     = "Managed-AllViewer"
}

resource "aws_acm_certificate" "app" {
  count             = var.app_domain == "" ? 0 : 1
  provider          = aws.edge
  domain_name       = var.app_domain
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

# The validation record lives at the domain's external DNS host (Cloudflare),
# so this only waits for ACM to see it and issue the certificate.
resource "aws_acm_certificate_validation" "app" {
  count           = var.app_domain == "" ? 0 : 1
  provider        = aws.edge
  certificate_arn = aws_acm_certificate.app[0].arn

  timeouts {
    create = "2h"
  }
}

resource "aws_cloudfront_distribution" "app" {
  provider            = aws.edge
  enabled             = true
  is_ipv6_enabled     = true
  comment             = var.name
  aliases             = var.app_domain == "" ? [] : [var.app_domain]
  http_version        = "http2and3"
  price_class         = "PriceClass_200"
  web_acl_id          = aws_wafv2_web_acl.app.arn
  wait_for_deployment = false

  origin {
    domain_name = aws_lb.app.dns_name
    origin_id   = "mentorhub-private-alb"

    vpc_origin_config {
      vpc_origin_id            = aws_cloudfront_vpc_origin.app.id
      origin_read_timeout      = 60
      origin_keepalive_timeout = 5
    }
  }

  default_cache_behavior {
    target_origin_id         = "mentorhub-private-alb"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.viewer.id
    compress                 = true
  }

  ordered_cache_behavior {
    path_pattern           = "/_next/static/*"
    target_origin_id       = "mentorhub-private-alb"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.static.id
    compress               = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = var.app_domain == ""
    acm_certificate_arn            = var.app_domain == "" ? null : aws_acm_certificate_validation.app[0].certificate_arn
    ssl_support_method             = var.app_domain == "" ? null : "sni-only"
    minimum_protocol_version       = var.app_domain == "" ? "TLSv1" : "TLSv1.2_2021"
  }
}
