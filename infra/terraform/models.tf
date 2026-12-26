resource "azurerm_cognitive_deployment" "chat" {
  name                 = "gpt-4.1-mini"
  cognitive_account_id = azurerm_cognitive_account.foundry.id

  # Foundry account operations can conflict when projects and deployments are
  # provisioned concurrently against the same account.
  depends_on = [azurerm_cognitive_account_project.researcher]

  model {
    format  = "OpenAI"
    name    = "gpt-4.1-mini"
    version = "2025-04-14"
  }

  sku {
    name     = "GlobalStandard"
    capacity = 50
  }
}

resource "azurerm_cognitive_deployment" "embedding" {
  name                 = "text-embedding-3-small"
  cognitive_account_id = azurerm_cognitive_account.foundry.id

  depends_on = [azurerm_cognitive_deployment.chat]

  model {
    format  = "OpenAI"
    name    = "text-embedding-3-small"
    version = "1"
  }

  sku {
    name     = "Standard"
    capacity = var.environment == "dev" ? 20 : 80
  }
}
