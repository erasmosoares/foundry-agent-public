data "azurerm_role_definition" "storage_blob_data_reader" {
  name  = "Storage Blob Data Reader"
  scope = data.azurerm_resource_group.app.id
}

data "azurerm_role_definition" "storage_blob_data_contributor" {
  name  = "Storage Blob Data Contributor"
  scope = data.azurerm_resource_group.app.id
}

resource "random_string" "knowledge_storage_suffix" {
  # The longest prefix is 18 characters for prod; 6 keeps the account within
  # Azure Storage's 24-character maximum while leaving a useful uniqueness range.
  length  = 6
  lower   = true
  numeric = true
  special = false
  upper   = false
}

resource "azurerm_storage_account" "knowledge" {
  name                            = "${local.knowledge_storage_account_prefix}${random_string.knowledge_storage_suffix.result}"
  resource_group_name             = data.azurerm_resource_group.app.name
  location                        = data.azurerm_resource_group.app.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags                            = merge(local.common_tags, { purpose = "knowledge-source" })

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 7
    }
  }
}

resource "azurerm_storage_container" "knowledge_source" {
  name                  = var.knowledge_source_container_name
  storage_account_id    = azurerm_storage_account.knowledge.id
  container_access_type = "private"
}

resource "azurerm_storage_container" "knowledge_manifest" {
  name                  = var.knowledge_manifest_container_name
  storage_account_id    = azurerm_storage_account.knowledge.id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "github_knowledge_source_reader" {
  scope              = azurerm_storage_container.knowledge_source.id
  role_definition_id = data.azurerm_role_definition.storage_blob_data_reader.id
  principal_id       = var.github_principal_id
  principal_type     = "ServicePrincipal"
}

resource "azurerm_role_assignment" "github_knowledge_manifest_contributor" {
  scope              = azurerm_storage_container.knowledge_manifest.id
  role_definition_id = data.azurerm_role_definition.storage_blob_data_contributor.id
  principal_id       = var.github_principal_id
  principal_type     = "ServicePrincipal"
}
