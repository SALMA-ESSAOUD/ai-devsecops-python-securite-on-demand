"""
Configuration de la clé API Stripe depuis les settings (tâche 1.4).
Importer ce module dans les vues/tâches qui appellent l'API Stripe.
"""
import stripe
from django.conf import settings

stripe.api_key = settings.STRIPE_SECRET_KEY
