variable "project_name" {
  description = "Base name used to derive dev and prod resource names."
  type        = string
  default     = "foundry-agent"

  validation {
    condition     = can(regex("^[a-z0-9]+(-[a-z0-9]+)*$", var.project_name)) && length(var.project_name) <= 40
    error_message = "Use up to 40 lowercase letters, digits, and single hyphens for project_name."
  }
}

variable "environment" {
  description = "Deployment environment; determines isolated resource names and state."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "subscription_id" {
  description = "Azure subscription containing the selected environment."
  type        = string
}

variable "github_principal_id" {
  description = "Object ID of the environment-specific GitHub Actions service principal."
  type        = string
}

variable "location" {
  description = "Azure region for the environment resources."
  type        = string
  default     = "canadaeast"
}

variable "knowledge_source_container_name" {
  description = "Private container holding this environment's source documents."
  type        = string
  default     = "knowledge-source"
}

variable "knowledge_manifest_container_name" {
  description = "Private container holding this environment's File Search manifest."
  type        = string
  default     = "knowledge-manifest"
}

locals {
  environment_prefix   = "${var.project_name}-${var.environment}"
  resource_group_name  = "rg-${local.environment_prefix}"
  foundry_account_name = "${local.environment_prefix}-account"
  foundry_project_name = "${local.environment_prefix}-project"

  # Storage account names must be globally unique and use lowercase letters/numbers.
  knowledge_storage_account_prefix = "knowledgestore${var.environment}"

  common_tags = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
  }
}
