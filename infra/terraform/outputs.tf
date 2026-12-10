# Sorties Terraform — staging SecOnDemand (P4).
# Affichées après `terraform apply`, à recopier dans les secrets
# GitHub du dépôt pour le workflow de déploiement continu.

output "staging_public_ip" {
  description = "Adresse IP publique de la VM staging."
  value       = azurerm_public_ip.staging.ip_address
}

output "staging_url" {
  description = "URL du site SecOnDemand en staging."
  value       = "http://${azurerm_public_ip.staging.ip_address}:8080"
}

output "grafana_url" {
  description = "URL de Grafana en staging."
  value       = "http://${azurerm_public_ip.staging.ip_address}:3000"
}

output "staging_ssh" {
  description = "Commande SSH pour se connecter à la VM staging."
  value       = "ssh ${var.admin_username}@${azurerm_public_ip.staging.ip_address}"
}
