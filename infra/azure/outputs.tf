output "function_app" {
  value = azurerm_function_app_flex_consumption.fn.name
}

output "inbox_containers" {
  value = [for c in azurerm_storage_container.inbox : c.name]
}
