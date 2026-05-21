# Configuração do Provider
terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
  }
}

provider "azurerm" {
  features {
    resource_group {
      prevent_deletion_if_contains_resources = false
    }
  }
}

# Vai buscar dinamicamente os dados da conta ativa no Azure CLI
data "azurerm_client_config" "current" {}

locals {

  # Gera um sufixo único baseado no ID do utilizador para evitar conflitos de nomes no Azure
  sufixo = substr(data.azurerm_client_config.current.object_id, 0, 8)
}

# 1. Criar o Resource Group
resource "azurerm_resource_group" "rg" {
  name     = "Noteify-RG-${local.sufixo}"
  location = "France Central"
}

# 2. Armazenamento
resource "azurerm_storage_account" "storage" {
  name                     = "noteifystor2${local.sufixo}"
  resource_group_name      = azurerm_resource_group.rg.name
  location                 = azurerm_resource_group.rg.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  # Permite que as pastas internas (contentores) possam ser expostas publicamente
  allow_nested_items_to_be_public = true
}

# Contentor para os PDFs e ficheiros submetidos pelos utilizadores
resource "azurerm_storage_container" "files" {
  name                  = "ficheiros-originais"
  storage_account_name  = azurerm_storage_account.storage.name
  container_access_type = "blob"
}

# Contentor para as capas/imagens geradas pela Azure Function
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
  partition_key_paths = ["/id"]
}

resource "azurerm_cosmosdb_sql_container" "coll_users" {
  name                = "utilizadores"
  resource_group_name = azurerm_resource_group.rg.name
  account_name        = azurerm_cosmosdb_account.cosmos.name
  database_name       = azurerm_cosmosdb_sql_database.db.name
  partition_key_paths = ["/email"]
}

# 4. Azure Container Registry 
resource "azurerm_container_registry" "acr" {
  name                = "noteifyreg${local.sufixo}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  sku                 = "Basic"
  admin_enabled       = true
}

# Automação local para compilar e enviar a imagem da Web App para o Registry
resource "null_resource" "build_docker_webapp"{
  depends_on = [azurerm_container_registry.acr]
  provisioner "local-exec"{
    command = "az acr build --registry ${azurerm_container_registry.acr.name} --image noteifyapp:latest --no-logs ./web-app"
    environment = {
      PYTHONIOENCODING = "utf-8"
    }
  }
}

# 5. App Service Plan e Web App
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
  depends_on =[null_resource.build_docker_webapp]

  site_config {
    always_on = false 
    application_stack {
      # Puxa a imagem compilada anteriormente do Azure Container Registry
      docker_image_name   = "noteifyapp:latest"
      docker_registry_url = "https://${azurerm_container_registry.acr.login_server}"
      docker_registry_username = azurerm_container_registry.acr.admin_username
      docker_registry_password = azurerm_container_registry.acr.admin_password
      
    }
  }
  
  app_settings = {

    # Injeção de variáveis de ambiente para o contentor Docker (Flask)
    "AZURE_STORAGE_CONNECTION_STRING"     = azurerm_storage_account.storage.primary_connection_string
    "COSMOS_DB_CONNECTION_STRING"         = azurerm_cosmosdb_account.cosmos.primary_sql_connection_string
    "FLASK_ENV"                           = "production"
    "WEBSITES_PORT"                       = "8000"
    "WEBSITES_ENABLE_APP_SERVICE_STORAGE" = "false"
    "DOCKER_REGISTRY_SERVER_URL"      = "https://${azurerm_container_registry.acr.login_server}"
    "DOCKER_REGISTRY_SERVER_USERNAME" = azurerm_container_registry.acr.admin_username
    "DOCKER_REGISTRY_SERVER_PASSWORD" = azurerm_container_registry.acr.admin_password
    "AZURE_FUNCTION_URL"         = "https://${azurerm_linux_function_app.worker.default_hostname}"
  }
}

# 6. Azure Function App 
resource "azurerm_linux_function_app" "worker" {
  name                       = "ntworker-${local.sufixo}" 
  resource_group_name        = azurerm_resource_group.rg.name
  location                   = azurerm_resource_group.rg.location
  service_plan_id            = azurerm_service_plan.plan.id
  
  storage_account_name       = azurerm_storage_account.storage.name
  storage_account_access_key = azurerm_storage_account.storage.primary_access_key
  webdeploy_publish_basic_authentication_enabled = true
  ftp_publish_basic_authentication_enabled       = true
  

  site_config {
    always_on = true
    application_stack {
      python_version = "3.11"
    }
    cors {
      allowed_origins = ["https://noteify-app-${local.sufixo}.azurewebsites.net"]
    }
  }

  app_settings = {

    "COSMOS_DB_DATABASE_NAME"         = azurerm_cosmosdb_sql_database.db.name
    "COSMOS_DB_CONTAINER_NAME"        = azurerm_cosmosdb_sql_container.coll_apontamentos.name

    # Configurações internas do Azure Functions
    "FUNCTIONS_EXTENSION_VERSION"     = "~4"
    "FUNCTIONS_WORKER_RUNTIME"        = "python"
    "AzureWebJobsFeatureFlags"        = "EnableWorkerIndexing"
    "AzureWebJobsStorage"             = azurerm_storage_account.storage.primary_connection_string
    
    # Connection Strings que o processador.py vai ler
    "AZURE_STORAGE_CONNECTION_STRING" = azurerm_storage_account.storage.primary_connection_string
    "COSMOS_DB_CONNECTION_STRING"     = azurerm_cosmosdb_account.cosmos.primary_sql_connection_string
    "SCM_DO_BUILD_DURING_DEPLOYMENT"  = "true"
    "ENABLE_ORYX_BUILD"               = "true"
  }
}

# CI/CD: Liga a Azure Function diretamente ao repositório GitHub
resource "azurerm_app_service_source_control" "github_link"{
  app_id = azurerm_linux_function_app.worker.id
  repo_url         = "https://github.com/ejnpa/Noteify"
  branch           = "main"
  github_action_configuration {
    code_configuration{
      runtime_stack = "python"
      runtime_version = "3.11"
    }
  }
}

# --- OUTPUTS ---
output "chave_do_storage" {
  value     = azurerm_storage_account.storage.primary_connection_string
  sensitive = true
}

output "chave_do_cosmos" {
  value     = azurerm_cosmosdb_account.cosmos.primary_sql_connection_string
  sensitive = true
}

# GERA AUTOMATICAMENTE O FICHEIRO .ENV COM AS NOVAS CHAVES
resource "local_file" "env_local" {
  filename = "${path.module}/web-app/.env" 
  content  = <<EOT
AZURE_STORAGE_CONNECTION_STRING="${azurerm_storage_account.storage.primary_connection_string}"
COSMOS_DB_CONNECTION_STRING="${azurerm_cosmosdb_account.cosmos.primary_sql_connection_string}"
AZURE_FUNCTION_URL="https://${azurerm_linux_function_app.worker.default_hostname}"
FLASK_ENV="development"
FLASK_DEBUG=1
EOT
}

# Trigger para atualizar o GitHub Actions via script PowerShell
resource "null_resource" "update_github" {
  depends_on = [azurerm_app_service_source_control.github_link]
  triggers={
    always_run = timestamp()
  }
  provisioner "local-exec" {
    interpreter = ["PowerShell", "-ExecutionPolicy", "Bypass", "-Command"]
    command     = "& \"$PWD\\deploy.ps1\" '${azurerm_linux_function_app.worker.name}' '${azurerm_resource_group.rg.name}'"
}
}