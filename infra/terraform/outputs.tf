output "project_endpoint" {
  value = "https://${azurerm_cognitive_account.foundry.name}.services.ai.azure.com/api/projects/${azurerm_cognitive_account_project.researcher.name}"
}

output "environment" {
  value = var.environment
}

output "resource_group_name" {
  value = data.azurerm_resource_group.app.name
}

output "foundry_account_name" {
  value = azurerm_cognitive_account.foundry.name
}

output "foundry_project_name" {
  value = azurerm_cognitive_account_project.researcher.name
}

output "model_deployment_name" {
  value = azurerm_cognitive_deployment.chat.name
}

output "foundry_resource_id" {
  value = azurerm_cognitive_account.foundry.id
}

output "knowledge_storage_account_name" {
  value = azurerm_storage_account.knowledge.name
}

output "knowledge_source_container_name" {
  value = azurerm_storage_container.knowledge_source.name
}

output "knowledge_manifest_container_name" {
  value = azurerm_storage_container.knowledge_manifest.name
}
