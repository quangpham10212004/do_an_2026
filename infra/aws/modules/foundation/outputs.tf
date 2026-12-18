output "vpc_id" {
  value = aws_vpc.main.id
}

output "public_subnet_ids" {
  value      = [for subnet in aws_subnet.public : subnet.id]
  depends_on = [aws_route_table_association.public]
}

output "private_subnet_ids" {
  value      = [for subnet in aws_subnet.private : subnet.id]
  depends_on = [aws_route_table_association.private]
}

output "app_security_group_id" {
  value = aws_security_group.main["app"].id
}

output "alb_security_group_id" {
  value = aws_security_group.main["alb"].id
}

output "jitsi_security_group_id" {
  value = aws_security_group.main["jitsi"].id
}

output "db_address" {
  value = aws_db_instance.main.address
}

output "db_master_secret_arn" {
  value = aws_db_instance.main.master_user_secret[0].secret_arn
}

output "redis_address" {
  value = aws_elasticache_replication_group.main.primary_endpoint_address
}

output "bucket_name" {
  value = aws_s3_bucket.files.bucket
}

output "bucket_arn" {
  value = aws_s3_bucket.files.arn
}

output "repository_urls" {
  value = { for service, repository in aws_ecr_repository.service : service => repository.repository_url }
}
