# SecOnDemand — infrastructure staging AWS (tâche 3.5)
# Une VM EC2 qui héberge la pile Docker Compose complète :
# db, backend, web, nginx, Prometheus, Grafana.
# Le cahier des charges prévoit Azure en référence, avec une architecture
# transposable à un autre fournisseur grâce à Terraform (section 4.3).
# Azure for Students ayant refusé la vérification du domaine universitaire,
# le staging est déployé sur AWS (compte gratuit, crédits étudiants).

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # État local pour le staging étudiant : le fichier .tfstate ne doit
  # jamais être commité (il est dans .gitignore).
}

provider "aws" {
  region = var.region
}

# Image Ubuntu 22.04 LTS officielle Canonical, la plus récente.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# Clé SSH publique de la personne qui déploie : aucun mot de passe SSH.
resource "aws_key_pair" "staging" {
  key_name   = "secondemand-staging"
  public_key = var.ssh_public_key

  tags = {
    Projet = "SecOnDemand"
    Env    = "staging"
  }
}

# Groupe de sécurité : seuls les ports nécessaires sont ouverts.
resource "aws_security_group" "staging" {
  name        = "secondemand-staging-sg"
  description = "SecOnDemand staging : SSH restreint, site 8080, Grafana restreint"

  ingress {
    description = "SSH depuis l adresse de la personne qui deploie"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.ssh_source_address]
  }

  ingress {
    description = "Site SecOnDemand via nginx frontal (tests ZAP/Burp)"
    from_port   = 8080
    to_port     = 8080
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # HTTPS public du staging (docker-compose.https.yml). Le port 80 ne sert
  # qu'à la redirection vers HTTPS et au défi ACME de Let's Encrypt.
  #checkov:skip=CKV_AWS_260:port 80 = redirection HTTPS et ACME uniquement, aucune page servie en clair
  ingress {
    description = "HTTP : redirection HTTPS et defi ACME Let's Encrypt"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "Site SecOnDemand en HTTPS (nginx, certificats sslip.io)"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "Grafana depuis l adresse de la personne qui deploie"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = [var.grafana_source_address]
  }

  egress {
    description = "HTTPS sortant : mises a jour, images Docker, API Stripe"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "HTTP sortant : depots de paquets Ubuntu"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "SMTP sortant : alertes Grafana"
    from_port   = 587
    to_port     = 587
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "DNS sortant"
    from_port   = 53
    to_port     = 53
    protocol    = "udp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Projet = "SecOnDemand"
    Env    = "staging"
  }
}

# VM staging : 2 vCPU / 4 Gio, assez pour les 6 conteneurs.
resource "aws_instance" "staging" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.instance_type
  key_name               = aws_key_pair.staging.key_name
  vpc_security_group_ids = [aws_security_group.staging.id]
  iam_instance_profile   = aws_iam_instance_profile.staging.name
  monitoring             = true
  ebs_optimized          = true

  # Durcissement : métadonnées IMDSv2 obligatoires.
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  # Installation de Docker au premier démarrage (cloud-init).
  user_data = <<-EOT
    #!/bin/bash
    set -e
    apt-get update
    apt-get install -y ca-certificates curl gnupg git
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    usermod -aG docker ubuntu
    systemctl enable docker
    systemctl start docker
    mkdir -p /opt/secondemand
    chown ubuntu:ubuntu /opt/secondemand
  EOT

  tags = {
    Name   = "secondemand-staging"
    Projet = "SecOnDemand"
    Env    = "staging"
  }
}

# Adresse IP publique stable : l'URL staging ne change pas au redémarrage.
resource "aws_eip" "staging" {
  instance = aws_instance.staging.id
  domain   = "vpc"

  tags = {
    Projet = "SecOnDemand"
    Env    = "staging"
  }
}

# Rôle IAM minimal attaché à la VM : aucune permission AWS accordée,
# la VM n'a pas besoin d'appeler les API AWS.
resource "aws_iam_role" "staging" {
  name = "secondemand-staging-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Projet = "SecOnDemand"
    Env    = "staging"
  }
}

resource "aws_iam_instance_profile" "staging" {
  name = "secondemand-staging-profile"
  role = aws_iam_role.staging.name
}
