# SecOnDemand — Staging Azure (Terraform) — P4, étape 5 (tâche 3.5)
# Propriétaire : P4 — Salma Essaoud.
#
# Une seule machine virtuelle, qui fait tourner exactement la même
# pile que docker compose en local (db, backend, web, nginx,
# Prometheus, Grafana). Choix volontairement simple : le but de la
# 3.5 est un staging qui marche pour ZAP (4.1) et Burp (4.2), pas une
# architecture à plusieurs services.
#
# Coût : VM Standard_B2s (2 vCPU, 4 Go de RAM — le minimum pour les
# 6 conteneurs), environ 30 $/mois en France Central. Le crédit
# Azure for Students (100 $) couvre environ 3 mois. Arrêter la VM
# quand personne ne teste (az vm deallocate) pour ne pas consommer
# de crédit : une VM arrêtée-désallouée ne coûte que le disque.
#
# Sécurité : connexion SSH par clé uniquement, pas de mot de passe.
# Ports ouverts : 22 (SSH, à restreindre à ton IP), 8080 (site),
# 3000 (Grafana, à restreindre à ton IP si possible), et pour le paiement
# Hyperswitch : 9050 (SDK), 8090 (API), 9000 (Control Center, restreint).
# Le fichier .tfvars avec les vraies valeurs ne se committe JAMAIS.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }

  # État Terraform en local pour l'instant (fichier terraform.tfstate,
  # à ne jamais committer). Quand l'équipe aura un stockage partagé,
  # on passera à un backend azurerm (compte de stockage Azure).
  backend "local" {}
}

provider "azurerm" {
  features {}
}

# ── Groupe de ressources ─────────────────────────────────────────────────
resource "azurerm_resource_group" "staging" {
  name     = "secondemand-staging-rg"
  location = var.location

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
    proprietaire  = "P4"
  }
}

# ── Réseau ───────────────────────────────────────────────────────────────
resource "azurerm_virtual_network" "staging" {
  name                = "secondemand-staging-vnet"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.staging.location
  resource_group_name = azurerm_resource_group.staging.name

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
  }
}

resource "azurerm_subnet" "staging" {
  name                 = "secondemand-staging-subnet"
  resource_group_name  = azurerm_resource_group.staging.name
  virtual_network_name = azurerm_virtual_network.staging.name
  address_prefixes     = ["10.0.1.0/24"]
}

# ── Sécurité réseau : seuls les ports nécessaires ────────────────────────
resource "azurerm_network_security_group" "staging" {
  name                = "secondemand-staging-nsg"
  location            = azurerm_resource_group.staging.location
  resource_group_name = azurerm_resource_group.staging.name

  # SSH — à restreindre à ton IP publique (var.ssh_source_address).
  security_rule {
    name                       = "SSH"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = var.ssh_source_address
    destination_address_prefix = "*"
  }


  # Site SecOnDemand (nginx, port 8080 comme en local).
  security_rule {
    name                       = "SecOnDemand-8080"
    priority                   = 120
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "8080"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  # Grafana — à restreindre à ton IP si possible (var.grafana_source_address).
  security_rule {
    name                       = "Grafana-3000"
    priority                   = 130
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "3000"
    source_address_prefix      = var.grafana_source_address
    destination_address_prefix = "*"
  }

  # Paiement Hyperswitch (TP2) : le navigateur du client charge le SDK (9050)
  # et appelle l'API Hyperswitch (8090 sur la VM, car 8080 est pris par le
  # site). Les clés secrètes restent côté serveur ; seule la clé publishable
  # circule dans le navigateur. Voir docs/securite/PAIEMENT_HYPERSWITCH.md.
  security_rule {
    name                       = "Hyperswitch-SDK-9050"
    priority                   = 140
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "9050"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Hyperswitch-API-8090"
    priority                   = 150
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "8090"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  # Control Center Hyperswitch (administration) : même restriction que SSH.
  security_rule {
    name                       = "Hyperswitch-ControlCenter-9000"
    priority                   = 160
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "9000"
    source_address_prefix      = var.ssh_source_address
    destination_address_prefix = "*"
  }

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
  }
}

# ── IP publique fixe ─────────────────────────────────────────────────────
resource "azurerm_public_ip" "staging" {
  name                = "secondemand-staging-ip"
  location            = azurerm_resource_group.staging.location
  resource_group_name = azurerm_resource_group.staging.name
  allocation_method   = "Static"
  sku                 = "Standard"

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
  }
}

resource "azurerm_network_interface" "staging" {
  #checkov:skip=CKV_AZURE_119:IP publique volontaire : le staging doit être joignable depuis Internet pour le site (8080), SSH par clé et les tests ZAP/Burp de P2 ; NSG restrictif, pas de mot de passe. À revoir en production (bastion / load balancer).
  name                = "secondemand-staging-nic"
  location            = azurerm_resource_group.staging.location
  resource_group_name = azurerm_resource_group.staging.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.staging.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.staging.id
  }

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
  }
}

# NSG aussi au niveau du sous-réseau (CKV2_AZURE_31), pas seulement
# sur l'interface réseau : défense en profondeur.
resource "azurerm_subnet_network_security_group_association" "staging" {
  subnet_id                 = azurerm_subnet.staging.id
  network_security_group_id = azurerm_network_security_group.staging.id
}

resource "azurerm_network_interface_security_group_association" "staging" {
  network_interface_id      = azurerm_network_interface.staging.id
  network_security_group_id = azurerm_network_security_group.staging.id
}

# ── Machine virtuelle staging ────────────────────────────────────────────
# Ubuntu 22.04 LTS. cloud-init installe Docker + le plugin Compose au
# premier démarrage (voir cloud-init.yaml dans ce dossier).
resource "azurerm_linux_virtual_machine" "staging" {
  name                = "secondemand-staging-vm"
  location            = azurerm_resource_group.staging.location
  resource_group_name = azurerm_resource_group.staging.name
  size                = var.vm_size
  admin_username      = var.admin_username

  network_interface_ids = [
    azurerm_network_interface.staging.id,
  ]

  admin_ssh_key {
    username   = var.admin_username
    public_key = var.ssh_public_key
  }

  # Pas de mot de passe : SSH par clé uniquement.
  disable_password_authentication = true

  # Aucune extension VM (CKV_AZURE_50) : rien à installer via Azure,
  # cloud-init suffit au premier démarrage.
  allow_extension_operations = false

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 30
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts"
    version   = "latest"
  }

  custom_data = base64encode(file("${path.module}/cloud-init.yaml"))

  tags = {
    projet        = "SecOnDemand"
    environnement = "staging"
    proprietaire  = "P4"
  }
}
