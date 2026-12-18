output "staging_public_ip" {
  description = "Adresse IP publique stable du staging"
  value       = aws_eip.staging.public_ip
}

output "staging_url" {
  description = "URL du site SecOnDemand en staging (à donner pour les tests ZAP/Burp)"
  value       = "http://${aws_eip.staging.public_ip}:8080"
}

output "grafana_url" {
  description = "URL Grafana du staging"
  value       = "http://${aws_eip.staging.public_ip}:3000"
}

output "staging_ssh" {
  description = "Commande SSH vers la VM staging"
  value       = "ssh ubuntu@${aws_eip.staging.public_ip}"
}
