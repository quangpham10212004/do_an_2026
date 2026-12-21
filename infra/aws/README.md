# MentorHub on AWS

The Terraform root provisions MentorHub in Singapore using private ECS Fargate tasks, a private ALB behind CloudFront and AWS WAF, PostgreSQL, Redis over TLS, and private S3. CloudFront assigns the public HTTPS hostname and sends origin traffic to the ALB over the private VPC connection. Jitsi runs on a separate EC2 instance with an Elastic IP and an automatically renewed IP certificate.

The default configuration uses one Fargate Spot task per service, one NAT gateway, a Single-AZ `db.t4g.micro` database, and one Redis node. Fargate Spot interruptions can briefly take individual services offline. Set `use_fargate_spot=false` for on-demand application tasks. The small Jitsi instance is sized for very small rooms.

## First deployment

Run the Terraform commands from this directory. Set `TF_VAR_account_id` to the approved AWS account and `TF_VAR_image_tag` to an unused release tag. The account check applies to both regional and CloudFront resources. The S3 state bucket must already exist with encryption, versioning, and public access blocked.

```sh
terraform init -backend-config="bucket=$STATE_BUCKET" \
  -backend-config="region=ap-southeast-1" -backend-config="key=mentorhub/terraform.tfstate"
terraform plan -target=module.foundation -target=aws_cloudfront_distribution.app \
  -target=aws_secretsmanager_secret.app -target=aws_secretsmanager_secret.jitsi -out=foundation.tfplan
terraform apply foundation.tfplan
./seed-secrets.sh
./publish-images.sh "$TF_VAR_image_tag"
terraform apply
./bootstrap-db.sh
terraform plan -var enable_services=true -out=services.tfplan
terraform apply services.tfplan
```

Keep `enable_services=true` in subsequent plans. The initial Service Connect clients can start before all service names exist. Once the services are stable, force one new ECS deployment for each service so each client has the complete endpoint list. Verify all nine services are stable, the ALB target is healthy, and the URL from `terraform output -raw app_url` returns successful responses for `/`, `/api/profile/mentors`, and `/api/learning/blog/posts?size=1`. The URL from `terraform output -raw jitsi_url` should serve `/external_api.js` over HTTPS.

## Custom domain

The app can be served from a hostname at an external DNS host, such as `mentorhub.stuffsy.site` in Cloudflare. Set `app_domain` in `deploy.auto.tfvars`, then request the certificate and read the records to create:

```sh
terraform apply -target='aws_acm_certificate.app'
terraform output app_domain_dns_records
```

Create both records as DNS-only (not proxied): the ACM validation CNAME and a CNAME from the app hostname to the CloudFront domain. Then run `terraform apply`. It waits for ACM to issue the certificate, adds the alias and certificate to CloudFront, and redeploys the services that build links from `FRONTEND_URL`. Keep the validation record so ACM can renew the certificate.

## Runtime configuration

- The initial admin email is `admin@mmp.local`. Authorized operators can retrieve its generated password from the `ADMIN_PASSWORD` field in the `mentorhub/app` secret. Bootstrap creates the logical databases, and the services apply their existing migrations at startup. The deployment itself loads no demo accounts or records.
- Production holds 30 approved demo mentors, added on 2026-12-22 from `scripts/seed_data/mentor_profiles.json` with their CVs. Their emails follow `scripts/seed_demo.py` (`mentor.<id>@demo.local` plus the seven older demo emails). They do not use the `Demo@123` password from the main README: their password is random and is kept outside this repository. The accounts were inserted into `auth_db` with verified emails, so no verification mail went to the non-existent `@demo.local` addresses. The rest of `seed_demo.py --attach-cvs` ran from a one-off task inside the VPC, because the gateway blocks `/internal/**`. A one-off task does not get Service Connect names, so it reached the services by their private task IPs. Real users can book these mentors, and nobody answers for them.
- Email is sent through Amazon SES SMTP from `no-reply@` at `app_domain` (see `email.tf`). Setup:
  1. Apply `aws_sesv2_email_identity.app`, `aws_iam_user.ses_smtp` and `aws_iam_user_policy.ses_smtp`, then create the records from `terraform output email_dns_records` as DNS-only records. SES verifies the domain once the DKIM records resolve.
  2. Run `./ses-smtp-credentials.sh`. It stores `SMTP_USERNAME` and `SMTP_PASSWORD` in `mentorhub/app` without printing them.
  3. Request SES production access for the region. Until it is granted, SES only delivers to verified recipient addresses.
  4. Release with `email_mode=smtp`. The SMTP host and sender default from the region and `app_domain`.

  In log mode the application cannot deliver verification messages to users. If SES rejects a message, registration still succeeds and the user can resend the link. Resend and password reset return `503 EMAIL_UNAVAILABLE`.
- Set `OPENAI_API_KEY` in `mentorhub/app` to enable live AI interviews. Set the MoMo merchant fields and callback configuration before using real payments. Redeploy the affected ECS services after changing a secret.
- The deployment uses immutable ECR tags. For a later release, publish the new images with a new tag, update `image_tag`, and apply the plan with services enabled.

## Continuous deployment

After the `CI` workflow succeeds on a push to `main`, `Deploy production` builds the tested commit's ten ARM64 images and publishes them to ECR under the full commit SHA. Existing tags are reused on retry. A single job plans and applies the ECS release, waits for all nine services to use the new tag, and checks the public app and Jitsi URLs. A commit superseded on `main` before apply is skipped. Pull request CI has no deploy job.

GitHub Actions authenticates through the OIDC provider and role in `github-actions.tf`. An AWS administrator can provision those resources with a targeted plan for `aws_iam_role_policy.github_production` using the production backend and inputs. The trust policy uses this repository's immutable OIDC subject for `main` and the deploy workflow name. The workflow contains the production AWS account, domain, email mode (`smtp`), and ECS capacity mode. Keep those values aligned with the production settings when changing infrastructure manually.

The release plan permits ECS task definition revisions and ECS service updates. It uses the running Jitsi AMI so releasing app code does not upgrade the video server. Apply other changes separately using the current production image tag. If a deploy fails, inspect its logs and the ECS deployment events. Re-run the failed jobs to retry a release while its commit is still at the tip of `main`.
