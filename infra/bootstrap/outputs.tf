output "project_name" {
  description = "Base name used for all project environments."
  value       = var.project_name
}

output "environment_resources" {
  description = "GitHub identity and Azure names for each environment."
  value = {
    for environment, application in azuread_application.github_actions : environment => {
      azure_client_id    = application.client_id
      azure_principal_id = azuread_service_principal.github_actions[environment].object_id
      resource_group     = azurerm_resource_group.app[environment].name
      foundry_account    = "${var.project_name}-${environment}-account"
      foundry_project    = "${var.project_name}-${environment}-project"
      storage_prefix     = "knowledgestore${environment}"
    }
  }
}

output "azure_tenant_id" {
  description = "Entra tenant ID for GitHub Actions."
  value       = data.azurerm_client_config.current.tenant_id
}

output "azure_subscription_id" {
  description = "Azure subscription ID used by the bootstrap."
  value       = data.azurerm_client_config.current.subscription_id
}

output "tf_state_resource_group" {
  value = azurerm_resource_group.state.name
}

output "tf_state_storage_account" {
  value = azurerm_storage_account.state.name
}

output "tf_state_container" {
  value = azurerm_storage_container.state.name
}
