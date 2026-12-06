# Azure side of edge-to-cloud-docai: an Event Grid-triggered Function App on Flex Consumption that only ever sees
# public and internal documents. There is no restricted inbox in the cloud by design.
terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 4.20" }
  }
}

provider "azurerm" {
  features {}
}

locals {
  name = "${var.prefix}-${var.environment}"
  tags = { system = "edge-to-cloud-docai", environment = var.environment, data_classes = "public,internal" }
}

resource "azurerm_resource_group" "rg" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

resource "azurerm_log_analytics_workspace" "logs" {
  name                = "log-${local.name}"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = local.tags
}

resource "azurerm_application_insights" "ai" {
  name                = "appi-${local.name}"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  workspace_id        = azurerm_log_analytics_workspace.logs.id
  application_type    = "other"
  tags                = local.tags
}

resource "azurerm_storage_account" "docs" {
  name                            = replace("st${local.name}", "-", "")
  resource_group_name             = azurerm_resource_group.rg.name
  location                        = azurerm_resource_group.rg.location
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  tags                            = local.tags

  blob_properties {
    delete_retention_policy {
      days = var.retention_days
    }
  }
}

resource "azurerm_storage_container" "inbox" {
  for_each              = toset(["inbox-public", "inbox-internal"])
  name                  = each.value
  storage_account_id    = azurerm_storage_account.docs.id
  container_access_type = "private"
}

resource "azurerm_storage_container" "deploy" {
  name                  = "deploy"
  storage_account_id    = azurerm_storage_account.docs.id
  container_access_type = "private"
}

resource "azurerm_user_assigned_identity" "fn" {
  name                = "id-${local.name}"
  location            = azurerm_resource_group.rg.location
  resource_group_name = azurerm_resource_group.rg.name
  tags                = local.tags
}

resource "azurerm_role_assignment" "blob_reader" {
  scope                = azurerm_storage_account.docs.id
  role_definition_name = "Storage Blob Data Owner"
  principal_id         = azurerm_user_assigned_identity.fn.principal_id
}

resource "azurerm_service_plan" "flex" {
  name                = "asp-${local.name}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  os_type             = "Linux"
  sku_name            = "FC1"
  tags                = local.tags
}

resource "azurerm_function_app_flex_consumption" "fn" {
  name                              = "func-${local.name}"
  resource_group_name               = azurerm_resource_group.rg.name
  location                          = azurerm_resource_group.rg.location
  service_plan_id                   = azurerm_service_plan.flex.id
  storage_container_type            = "blobContainer"
  storage_container_endpoint        = "${azurerm_storage_account.docs.primary_blob_endpoint}${azurerm_storage_container.deploy.name}"
  storage_authentication_type       = "UserAssignedIdentity"
  storage_user_assigned_identity_id = azurerm_user_assigned_identity.fn.id
  runtime_name                      = "python"
  runtime_version                   = "3.11"
  maximum_instance_count            = var.max_instances
  instance_memory_in_mb             = 2048
  tags                              = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.fn.id]
  }

  site_config {
    application_insights_connection_string = azurerm_application_insights.ai.connection_string
  }

  app_settings = {
    AZURE_CLIENT_ID    = azurerm_user_assigned_identity.fn.client_id
    DOCAI_LLM_ENDPOINT = var.llm_endpoint
    DOCAI_DATA_CLASSES = "public,internal"
  }
}

resource "azurerm_eventgrid_system_topic" "docs" {
  name                = "evgt-${local.name}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  source_resource_id  = azurerm_storage_account.docs.id
  topic_type          = "Microsoft.Storage.StorageAccounts"
  tags                = local.tags
}

resource "azurerm_eventgrid_system_topic_event_subscription" "inbox" {
  name                = "evgs-${local.name}-inbox"
  system_topic        = azurerm_eventgrid_system_topic.docs.name
  resource_group_name = azurerm_resource_group.rg.name

  included_event_types = ["Microsoft.Storage.BlobCreated"]

  subject_filter {
    subject_begins_with = "/blobServices/default/containers/inbox-"
  }

  azure_function_endpoint {
    function_id                       = "${azurerm_function_app_flex_consumption.fn.id}/functions/on_document"
    max_events_per_batch              = 1
    preferred_batch_size_in_kilobytes = 64
  }

  retry_policy {
    max_delivery_attempts = 10
    event_time_to_live    = 1440
  }
}
