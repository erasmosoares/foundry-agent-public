resource "azurerm_cognitive_account" "foundry" {
  name                       = local.foundry_account_name
  location                   = data.azurerm_resource_group.app.location
  resource_group_name        = data.azurerm_resource_group.app.name
  kind                       = "AIServices"
  sku_name                   = "S0"
  custom_subdomain_name      = local.foundry_account_name
  project_management_enabled = true
  tags                       = local.common_tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_account_project" "researcher" {
  name                 = local.foundry_project_name
  cognitive_account_id = azurerm_cognitive_account.foundry.id
  location             = data.azurerm_resource_group.app.location
  display_name         = local.foundry_project_name
  description          = "${var.environment} project for the Foundry Agent researcher."

  identity {
    type = "SystemAssigned"
  }
}
