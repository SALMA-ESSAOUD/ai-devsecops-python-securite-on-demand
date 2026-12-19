-- Hyperswitch auto-hébergé : BIN des cartes de test (correction de R-1).
--
-- Hyperswitch déduit le type de carte (crédit ou débit) du début du numéro
-- (BIN), en le cherchant dans la table cards_info. Dans une installation
-- locale, cette table est vide : un paiement confirmé par le SDK du
-- navigateur garde alors payment_method_type = NULL, et Hyperswitch refuse
-- ensuite de le rembourser (« Missing required param: payment_method_type »).
-- Hyperswitch Cloud fournit cette table remplie ; seule l'installation
-- auto-hébergée (local, staging) est concernée.
--
-- À lancer une fois sur la base de Hyperswitch (pas celle de SecOnDemand) :
--   docker exec -i hyperswitch-pg-1 psql -U db_user -d hyperswitch_db < docs/securite/campagne-paiement/cartes_test_bin.sql
-- Le script est rejouable : une ligne déjà présente est ignorée.

INSERT INTO cards_info (card_iin, card_issuer, card_network, card_type, card_issuing_country, date_created)
VALUES
    ('424242', 'Carte de test', 'Visa',       'credit', 'UNITEDSTATESOFAMERICA', now()),  -- 4242 4242 4242 4242 (succès)
    ('400000', 'Carte de test', 'Visa',       'credit', 'UNITEDSTATESOFAMERICA', now()),  -- 4000 0000 0000 0002 (refus)
    ('555555', 'Carte de test', 'Mastercard', 'credit', 'UNITEDSTATESOFAMERICA', now())   -- 5555 5555 5555 4444
ON CONFLICT (card_iin) DO NOTHING;
