# Variables Terraform — staging SecOnDemand (P4).
# Les valeurs sensibles (clé SSH) se passent par terraform.tfvars,
# jamais dans ce fichier, jamais dans Git.

variable "location" {
  description = "Région Azure du staging."
  type        = string
  default     = "francecentral"
}

variable "vm_size" {
  description = "Taille de la VM staging. B2s = 2 vCPU, 4 Go de RAM, le minimum pour les 6 conteneurs."
  type        = string
  default     = "Standard_B2s"
}

variable "admin_username" {
  description = "Utilisateur admin de la VM (connexion SSH)."
  type        = string
  default     = "azureuser"
}

variable "ssh_public_key" {
  description = "Clé publique SSH (contenu de ~/.ssh/id_ed25519.pub). Obligatoire, pas de valeur par défaut."
  type        = string
  sensitive   = true
}

variable "ssh_source_address" {
  description = "IP autorisée pour SSH (format CIDR, ex. 196.200.100.50/32). À restreindre à ton IP publique."
  type        = string
  default     = "0.0.0.0/0"
}

variable "grafana_source_address" {
  description = "IP autorisée pour Grafana (port 3000). À restreindre à ton IP publique si possible."
  type        = string
  default     = "0.0.0.0/0"
}
