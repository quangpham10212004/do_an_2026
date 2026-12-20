# Registration, password-reset and notification email is sent through Amazon SES SMTP.
# The sending domain is the app hostname, so DKIM aligns with the From address and Gmail accepts it.

locals {
  email_domain = var.app_domain
  smtp_host    = var.smtp_host != "" ? var.smtp_host : "email-smtp.${var.region}.amazonaws.com"
  email_from   = var.email_from != "" ? var.email_from : (local.email_domain == "" ? "" : "MentorHub <no-reply@${local.email_domain}>")
}

resource "aws_sesv2_email_identity" "app" {
  count = local.email_domain == "" ? 0 : 1

  email_identity = local.email_domain
}

# SMTP credentials are derived from this user's access key by ./ses-smtp-credentials.sh,
# which stores them in the app secret so they never enter Terraform state.
resource "aws_iam_user" "ses_smtp" {
  count = local.email_domain == "" ? 0 : 1

  name = "${var.name}-ses-smtp"
}

resource "aws_iam_user_policy" "ses_smtp" {
  count = local.email_domain == "" ? 0 : 1

  name = "send-from-app-domain"
  user = aws_iam_user.ses_smtp[0].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "ses:SendRawEmail"
      Resource = aws_sesv2_email_identity.app[0].arn
    }]
  })
}

output "email_dns_records" {
  description = "DNS-only records to create at the DNS host of app_domain so SES can sign and deliver email."
  value = local.email_domain == "" ? [] : concat(
    [for token in aws_sesv2_email_identity.app[0].dkim_signing_attributes[0].tokens : {
      name  = "${token}._domainkey.${local.email_domain}"
      type  = "CNAME"
      value = "${token}.dkim.amazonses.com"
    }],
    [{
      name  = "_dmarc.${local.email_domain}"
      type  = "TXT"
      value = "v=DMARC1; p=none;"
    }]
  )
}

output "ses_smtp_user" {
  value = local.email_domain == "" ? null : aws_iam_user.ses_smtp[0].name
}
