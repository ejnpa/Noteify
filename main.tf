# Configuração do Provider
terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
    azuread = {
       source = "hashicorp/azuread"
       version = "~> 2.0" 
    }
  }
}

provider "azurerm" {
  features {}
}



locals {
  nome_utilizador = "emanuel" # A tua colega muda isto para "rita", por exemplo
  sufixo          = local.nome_utilizador
}

# 1. Criar o Resource Group
resource "azurerm_resource_group" "rg" {
  name     = "Noteify-RG-${local.sufixo}"
  location = "France Central"
}

resource "azurerm_storage_account" "storage" {
  name                     = "noteifystor${local.sufixo}2026"
  resource_group_name      = azurerm_resource_group.rg.name
  location                 = azurerm_resource_group.rg.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
}


resource "azurerm_storage_container" "files" {
  name                  = "ficheiros-originais"
  storage_account_name  = azurerm_storage_account.storage.name
  container_access_type = "private"
}

resource "azurerm_storage_container" "miniaturas" {
  name                  = "miniaturas"
  storage_account_name  = azurerm_storage_account.storage.name
  container_access_type = "blob"
}

# 3. CosmosDB 
resource "azurerm_cosmosdb_account" "cosmos" {
  name                = "noteify-db-${local.sufixo}"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  offer_type          = "Standard"
  kind                = "GlobalDocumentDB"

  consistency_policy {
    consistency_level = "Session"
  }

geo_location {
    location          = azurerm_resource_group.rg.location
    failover_priority = 0
  }

capabilities {
    name = "EnableServerless"
  }
}

resource "azurerm_cosmosdb_sql_database" "db" {
  name                = "NoteifyDB"
  resource_group_name = azurerm_resource_group.rg.name
  account_name        = azurerm_cosmosdb_account.cosmos.name
}

resource "azurerm_cosmosdb_sql_container" "coll_apontamentos" {
  name                = "apontamentos"
  resource_group_name = azurerm_resource_group.rg.name
  account_name        = azurerm_cosmosdb_account.cosmos.name
  database_name       = azurerm_cosmosdb_sql_database.db.name
  partition_key_paths  = ["/id"]
}

resource "azurerm_cosmosdb_sql_container" "coll_users" {
  name                = "utilizadores"
  resource_group_name = azurerm_resource_group.rg.name
  account_name        = azurerm_cosmosdb_account.cosmos.name
  database_name       = azurerm_cosmosdb_sql_database.db.name
  partition_key_paths  = ["/email"]
}

# 4. Azure Container Registry (Para o requisito do Docker)
resource "azurerm_container_registry" "acr" {
  name                = "noteifyreg${local.sufixo}2026"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  sku                 = "Basic"
  admin_enabled       = true
}

# 5. App Service Plan e Web App (Onde o Docker vai correr)
resource "azurerm_service_plan" "plan" {
  name                = "noteify-plan-${local.sufixo}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  os_type             = "Linux"
  sku_name            = "B1" 
}

resource "azurerm_linux_web_app" "webapp" {
  name                = "noteify-app-${local.sufixo}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_service_plan.plan.location
  service_plan_id     = azurerm_service_plan.plan.id

  site_config {
    always_on = false 
    application_stack {

      #informação do docker
      docker_image_name = "noteifyapp:latest"
      docker_registry_url = "https://${azurerm_container_registry.acr.login_server}"
      docker_registry_username = azurerm_container_registry.acr.admin_username
      docker_registry_password = azurerm_container_registry.acr.admin_password
  }
  }
  
  app_settings={
    "AZURE_STORAGE_CONNECTION_STRING" = azurerm_storage_account.storage.primary_connection_string

    "COSMOS_DB_CONNECTION_STRING"     = azurerm_cosmosdb_account.cosmos.connection_strings[0]

    "FLASK_ENV"                       = "production"

    "WEBSITES_PORT"                  = "8000"
    
    "SCM_DO_BUILD_DURING_DEPLOYMENT" = "true"

    "DOCKER_REGISTRY_SERVER_URL"      = "https://${azurerm_container_registry.acr.login_server}"
    "DOCKER_REGISTRY_SERVER_USERNAME" = azurerm_container_registry.acr.admin_username
    "DOCKER_REGISTRY_SERVER_PASSWORD" = azurerm_container_registry.acr.admin_password
    
    "WEBSITES_ENABLE_APP_SERVICE_STORAGE" = "false"
  }

}
# 6. Azure Function App 
  resource "azurerm_linux_function_app" "worker" {
  name                       = "ntworker-${local.sufixo}" 
  resource_group_name        = azurerm_resource_group.rg.name
  location                   = azurerm_resource_group.rg.location
  
  
  service_plan_id            = azurerm_service_plan.plan.id
  
  # A Function precisa da Storage Account para gerir os seus ficheiros internos
  storage_account_name       = azurerm_storage_account.storage.name
  storage_account_access_key = azurerm_storage_account.storage.primary_access_key

  site_config {
    application_stack {
      python_version = "3.11" 
    }
  }

  # Injeção das chaves 
  app_settings = {
    "AZURE_STORAGE_CONNECTION_STRING" = azurerm_storage_account.storage.primary_connection_string
    "COSMOS_DB_CONNECTION_STRING"     = azurerm_cosmosdb_account.cosmos.connection_strings[0]
    "FUNCTIONS_WORKER_RUNTIME"        = "python"
    "AzureWebJobsFeatureFlags"        = "EnableWorkerIndexing"
    "SCM_DO_BUILD_DURING_DEPLOYMENT"  = true
  }
}

# --- OUTPUTS ---
output "chave_do_storage" {
  value     = azurerm_storage_account.storage.primary_connection_string
  sensitive = true
}

output "chave_do_cosmos" {
  value     = azurerm_cosmosdb_account.cosmos.connection_strings[0]
  sensitive = true
}

