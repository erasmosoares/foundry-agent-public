variable "project_name" {
  description = "Base name used for the dev and prod resources."
  type        = string
  default     = "foundry-agent"

  validation {
    condition     = can(regex("^[a-z0-9]+(-[a-z0-9]+)*$", var.project_name)) && length(var.project_name) <= 40
    error_message = "Use up to 40 lowercase letters, digits, and single hyphens for project_name."
  }
}

variable "subscription_id" {
  description = "Azure subscription ID for the environments and Terraform state."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F-]{36}$", var.subscription_id))
    error_message = "subscription_id must be the Azure subscription GUID."
  }
}

variable "github_owner" {
  description = "GitHub owner or organization name (not its numeric ID)."
  type        = string
}

variable "github_repository" {
  description = "GitHub repository name."
  type        = string
}

variable "github_owner_id" {
  description = "Immutable numeric GitHub owner ID used in the OIDC subject."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "github_owner_id must be the numeric GitHub owner ID."
  }
}

variable "github_repository_id" {
  description = "Immutable numeric GitHub repository ID used in the OIDC subject."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "github_repository_id must be the numeric GitHub repository ID."
  }
}

variable "location" {
  description = "Azure region for the environments and state resources."
  type        = string
  default     = "canadaeast"
}

variable "state_storage_account_prefix" {
  description = "Lowercase prefix for the globally unique Terraform state Storage Account name."
  type        = string
  default     = "tfstate"

  validation {
    condition     = can(regex("^[a-z0-9]{3,16}$", var.state_storage_account_prefix))
    error_message = "Use a prefix of 3-16 lowercase letters or numbers."
  }
}

variable "state_container_name" {
  description = "Private container holding the per-environment Terraform state blobs."
  type        = string
  default     = "tfstate"
}
