variable "prefix" {
  type        = string
  default     = "docai"
  description = "Short name used in every resource name"
}

variable "environment" {
  type        = string
  default     = "dev"
  description = "dev, test or prod"
}

variable "location" {
  type        = string
  default     = "westeurope"
  description = "EU region; documents never leave it"
  validation {
    condition     = contains(["westeurope", "northeurope", "germanywestcentral", "francecentral"], var.location)
    error_message = "Only EU regions are allowed."
  }
}

variable "retention_days" {
  type        = number
  default     = 7
  description = "Days a processed document stays in the inbox before deletion"
}

variable "max_instances" {
  type        = number
  default     = 40
  description = "Upper bound on Function App instances (cost ceiling)"
}

variable "llm_endpoint" {
  type        = string
  default     = ""
  description = "OpenAI-compatible endpoint of the hosted open-weight model in the same region"
}
