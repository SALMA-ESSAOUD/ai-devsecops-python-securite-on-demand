variable "region" {
  description = "Région AWS du staging (eu-north-1 = Stockholm, région du compte)"
  type        = string
  default     = "eu-north-1"
}

variable "instance_type" {
  # m7i-flex.large : type validé lors de la mise en service du staging
  # le 18 décembre 2026. Le plan gratuit du compte a refusé t3.medium ;
  # m7i-flex.large héberge les 6 conteneurs Docker du staging.
  description = "Type d'instance EC2 du staging, validé à la mise en service"
  type        = string
  default     = "m7i-flex.large"
}

variable "ssh_public_key" {
  description = "Clé SSH publique de la personne qui déploie (jamais la clé privée)"
  type        = string
  sensitive   = true
}

variable "ssh_source_address" {
  # Le CD staging se connecte depuis les runners GitHub Actions, dont
  # les adresses IP changent à chaque exécution : le staging utilise
  # donc 0.0.0.0/0 pour le port 22. L'accès reste protégé par clé SSH
  # uniquement, sans mot de passe. Hors CD, restreindre à un /32.
  description = "Adresse autorisée en SSH (0.0.0.0/0 requis pour les runners GitHub Actions du CD)"
  type        = string
}

variable "grafana_source_address" {
  description = "Adresse IP publique autorisée sur Grafana, au format x.x.x.x/32"
  type        = string
}
