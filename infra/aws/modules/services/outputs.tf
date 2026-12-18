output "cluster_name" {
  value = aws_ecs_cluster.app.name
}

output "bootstrap_task_definition_arn" {
  value = aws_ecs_task_definition.bootstrap.arn
}

output "bootstrap_log_group" {
  value = aws_cloudwatch_log_group.bootstrap.name
}

output "service_names" {
  value = sort(keys(aws_ecs_service.app))
}
