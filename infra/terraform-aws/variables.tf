variable "region" {
  description = "Région AWS du staging (eu-north-1 = Stockholm, région du compte)"
  type        = string
  default     = "eu-north-1"
}

variable "instance_type" {
  description = "Type d'instance EC2 : t3.medium = 2 vCPU / 4 Gio, assez pour les 6 conteneurs"
  type        = string
  default     = "t3.medium"
}

variable "ssh_public_key" {
  description = "Clé SSH publique de la personne qui déploie (jamais la clé privée)"
  type        = string
  sensitive   = true
}

variable "ssh_source_address" {
  description = "Adresse IP publique autorisée en SSH, au format x.x.x.x/32"
  type        = string
}

variable "grafana_source_address" {
  description = "Adresse IP publique autorisée sur Grafana, au format x.x.x.x/32"
  type        = string
}
