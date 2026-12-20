locals {
  github_repository_subject = "repo:quangpham10212004@145160770/do_an_2026@1309536478"
  github_oidc_host          = "token.actions.githubusercontent.com"
  release_state_bucket      = "arn:aws:s3:::${var.name}-tfstate-${var.account_id}-${var.region}"
  release_state_object      = "${local.release_state_bucket}/${var.name}/terraform.tfstate"
  release_ecs_arn           = "arn:aws:ecs:${var.region}:${var.account_id}"
  release_iam_arn           = "arn:aws:iam::${var.account_id}"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://${local.github_oidc_host}"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "github_production" {
  name = "${var.name}-github-production"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${local.github_oidc_host}:aud"      = "sts.amazonaws.com"
          "${local.github_oidc_host}:sub"      = "${local.github_repository_subject}:ref:refs/heads/main"
          "${local.github_oidc_host}:workflow" = "Deploy production"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "github_production" {
  name = "publish-and-release"
  role = aws_iam_role.github_production.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "RegistryLogin"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Sid    = "PublishProjectImages"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:CompleteLayerUpload",
          "ecr:DescribeRepositories", "ecr:GetDownloadUrlForLayer", "ecr:InitiateLayerUpload",
          "ecr:ListTagsForResource", "ecr:PutImage", "ecr:UploadLayerPart"
        ]
        Resource = "arn:aws:ecr:${var.region}:${var.account_id}:repository/${var.name}/*"
      },
      {
        Sid      = "ReadStateBucket"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = local.release_state_bucket
      },
      {
        Sid      = "UpdateStateObject"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = local.release_state_object
      },
      {
        Sid      = "ManageStateLock"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "${local.release_state_object}.tflock"
      },
      {
        Sid    = "InspectFileBucketConfiguration"
        Effect = "Allow"
        Action = [
          "s3:GetAccelerateConfiguration", "s3:GetBucket*", "s3:GetEncryptionConfiguration",
          "s3:GetLifecycleConfiguration", "s3:GetReplicationConfiguration", "s3:ListBucket", "s3:ListTagsForResource"
        ]
        Resource = "arn:aws:s3:::${var.name}-${var.account_id}-files"
      },
      {
        Sid      = "InspectAppSecretMetadata"
        Effect   = "Allow"
        Action   = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy"]
        Resource = [aws_secretsmanager_secret.app.arn, aws_secretsmanager_secret.jitsi.arn]
      },
      {
        Sid      = "InspectPublicJitsiAmiParameter"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = "arn:aws:ssm:${var.region}::parameter/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
      },
      {
        Sid      = "RegisterTaskDefinitions"
        Effect   = "Allow"
        Action   = ["ecs:RegisterTaskDefinition", "ecs:DescribeTaskDefinition"]
        Resource = "*"
      },
      {
        Sid      = "ManageProjectTaskDefinitionRevisions"
        Effect   = "Allow"
        Action   = ["ecs:DeregisterTaskDefinition", "ecs:TagResource", "ecs:ListTagsForResource"]
        Resource = "${local.release_ecs_arn}:task-definition/${var.name}-*:*"
      },
      {
        Sid      = "UpdateProjectServices"
        Effect   = "Allow"
        Action   = ["ecs:DescribeServices", "ecs:ListTagsForResource", "ecs:UpdateService"]
        Resource = "${local.release_ecs_arn}:service/${var.name}/*"
      },
      {
        Sid    = "PassProjectTaskRoles"
        Effect = "Allow"
        Action = "iam:PassRole"
        Resource = [
          "${local.release_iam_arn}:role/${var.name}-app-execution",
          "${local.release_iam_arn}:role/${var.name}-bootstrap-execution",
          "${local.release_iam_arn}:role/${var.name}-object-storage"
        ]
        Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } }
      },
      {
        Sid    = "RefreshProjectIdentityResources"
        Effect = "Allow"
        Action = [
          "iam:GetInstanceProfile", "iam:GetOpenIDConnectProvider", "iam:GetRole", "iam:GetRolePolicy",
          "iam:ListAttachedRolePolicies", "iam:ListInstanceProfileTags", "iam:ListOpenIDConnectProviderTags",
          "iam:ListRolePolicies", "iam:ListRoleTags", "iam:GetUser", "iam:GetUserPolicy", "iam:ListUserTags"
        ]
        Resource = [
          "${local.release_iam_arn}:instance-profile/${var.name}-*",
          "${local.release_iam_arn}:oidc-provider/${local.github_oidc_host}",
          "${local.release_iam_arn}:role/${var.name}-*",
          "${local.release_iam_arn}:user/${var.name}-*"
        ]
      },
      {
        Sid      = "RefreshEmailIdentity"
        Effect   = "Allow"
        Action   = ["ses:GetEmailIdentity", "ses:ListTagsForResource"]
        Resource = "arn:aws:ses:${var.region}:${var.account_id}:identity/*"
      },
      {
        Sid    = "RefreshInfrastructureMetadata"
        Effect = "Allow"
        Action = [
          "acm:DescribeCertificate", "acm:ListTagsForCertificate",
          "cloudfront:GetCachePolicy", "cloudfront:GetDistribution", "cloudfront:GetOriginRequestPolicy", "cloudfront:GetVpcOrigin",
          "cloudfront:ListCachePolicies", "cloudfront:ListOriginRequestPolicies", "cloudfront:ListTagsForResource",
          "cloudwatch:DescribeAlarms", "cloudwatch:ListTagsForResource",
          "ec2:Describe*", "ec2:GetManagedPrefixListEntries",
          "ecs:DescribeClusters", "ecs:ListTagsForResource",
          "elasticache:Describe*", "elasticache:ListTagsForResource",
          "elasticloadbalancing:Describe*",
          "logs:DescribeLogGroups", "logs:ListTagsForResource",
          "rds:Describe*", "rds:ListTagsForResource",
          "servicediscovery:GetNamespace", "servicediscovery:GetOperation", "servicediscovery:GetService", "servicediscovery:ListTagsForResource",
          "wafv2:GetWebACL", "wafv2:ListTagsForResource"
        ]
        Resource = "*"
      }
    ]
  })
}
