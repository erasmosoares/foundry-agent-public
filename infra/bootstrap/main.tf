data "azurerm_client_config" "current" {}

locals {
  environments = toset(["dev", "prod"])
  environment_names = {
    for environment in local.environments : environment => "${var.project_name}-${environment}"
  }
}

data "azurerm_role_definition" "contributor" {
  name = "Contributor"
}

data "azurerm_role_definition" "user_access_administrator" {
  name = "User Access Administrator"
}

data "azurerm_role_definition" "storage_blob_data_contributor" {
  name = "Storage Blob Data Contributor"
}

data "azurerm_role_definition" "foundry_user" {
  name  = "Foundry User"
  scope = azurerm_resource_group.app["dev"].id
}

resource "azurerm_resource_group" "state" {
  name     = "rg-${var.project_name}-state"
  location = var.location
  tags = {
    project     = var.project_name
    purpose     = "terraform-state"
    environment = "shared"
  }
}

resource "azurerm_resource_group" "app" {
  for_each = local.environment_names

  name     = "rg-${each.value}"
  location = var.location
  tags = {
    project     = var.project_name
    environment = each.key
    managed_by  = "terraform"
  }
}

resource "random_string" "state_account_suffix" {
  length  = 8
  lower   = true
  numeric = true
  special = false
  upper   = false
}

resource "azurerm_storage_account" "state" {
  name                            = "${var.state_storage_account_prefix}${random_string.state_account_suffix.result}"
  resource_group_name             = azurerm_resource_group.state.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags = {
    project     = var.project_name
    purpose     = "terraform-state"
    environment = "shared"
  }
}

resource "azurerm_storage_container" "state" {
  name                  = var.state_container_name
  storage_account_id    = azurerm_storage_account.state.id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "bootstrap_user_state_access" {
  scope              = azurerm_storage_container.state.id
  role_definition_id = data.azurerm_role_definition.storage_blob_data_contributor.id
  principal_id       = data.azurerm_client_config.current.object_id
  principal_type     = "User"
}

resource "azuread_application" "github_actions" {
  for_each = local.environment_names

  display_name     = "${each.value}-github"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azurerm_client_config.current.object_id]

  feature_tags {
    enterprise = true
  }
}

resource "azuread_service_principal" "github_actions" {
  for_each = azuread_application.github_actions

  client_id                    = each.value.client_id
  app_role_assignment_required = false
  owners                       = [data.azurerm_client_config.current.object_id]
}

resource "azuread_application_federated_identity_credential" "github_actions" {
  for_each = local.environment_names

  application_id = azuread_application.github_actions[each.key].id
  display_name   = "github-${each.key}"
  description    = "GitHub Actions deployment for ${var.github_owner}/${var.github_repository} (${each.key})."
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://token.actions.githubusercontent.com"
  subject        = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repository}@${var.github_repository_id}:environment:${each.key}"
}

resource "azurerm_role_assignment" "github_resource_contributor" {
  for_each = azurerm_resource_group.app

  scope              = each.value.id
  role_definition_id = data.azurerm_role_definition.contributor.id
  principal_id       = azuread_service_principal.github_actions[each.key].object_id
  principal_type     = "ServicePrincipal"
}

resource "azurerm_role_assignment" "github_role_assignment_admin" {
  for_each = azurerm_resource_group.app

  scope              = each.value.id
  role_definition_id = data.azurerm_role_definition.user_access_administrator.id
  principal_id       = azuread_service_principal.github_actions[each.key].object_id
  principal_type     = "ServicePrincipal"
}

resource "azurerm_role_assignment" "github_foundry_user" {
  for_each = azurerm_resource_group.app

  scope              = each.value.id
  role_definition_id = data.azurerm_role_definition.foundry_user.id
  principal_id       = azuread_service_principal.github_actions[each.key].object_id
  principal_type     = "ServicePrincipal"
}

resource "azurerm_role_assignment" "github_state_access" {
  for_each = azuread_service_principal.github_actions

  scope              = azurerm_storage_container.state.id
  role_definition_id = data.azurerm_role_definition.storage_blob_data_contributor.id
  principal_id       = each.value.object_id
  principal_type     = "ServicePrincipal"
}
