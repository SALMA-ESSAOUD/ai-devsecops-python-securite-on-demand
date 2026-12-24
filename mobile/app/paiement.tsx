import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';

import { ApiError } from '../src/api/client';
import {
  attendreConfirmation,
  commandesAPayer,
  creerPaiement,
  formaterMontant,
  type Commande,
} from '../src/payments/api';
import { ouvrirPagePaiement, urlPagePaiement } from '../src/payments/navigateur';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

type Message = { type: 'info' | 'erreur'; texte: string } | null;

/** Message neutre : le détail technique d'une erreur ne s'affiche pas (OWASP M4). */
function messagePourErreur(e: unknown): string {
  if (e instanceof ApiError && e.status === 429) {
    return 'Trop de tentatives de paiement. Réessayez plus tard.';
  }
  if (e instanceof ApiError && e.status === 503) {
    return 'Le service de paiement est momentanément indisponible.';
  }
  return 'Le paiement n’a pas pu être lancé.';
}

export default function Paiement() {
  const [commandes, setCommandes] = useState<Commande[] | null>(null);
  const [chargement, setChargement] = useState(false);
  const [enCours, setEnCours] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);

  const charger = useCallback(
    () =>
      commandesAPayer()
        .then(setCommandes)
        .catch(() =>
          setMessage({ type: 'erreur', texte: 'Impossible de charger vos commandes.' }),
        ),
    [],
  );

  // À chaque retour sur l'onglet : une commande vient peut-être d'être créée.
  useFocusEffect(
    useCallback(() => {
      void charger();
    }, [charger]),
  );

  const actualiser = () => {
    setChargement(true);
    void charger().finally(() => setChargement(false));
  };

  async function payer(commande: Commande) {
    setMessage(null);
    setEnCours(commande.id);
    try {
      const { client_secret: secret } = await creerPaiement(commande.id);
      const url = urlPagePaiement(commande.id, secret, commande.montant_centimes, commande.devise);
      const retour = await ouvrirPagePaiement(url);
      // Que l'utilisateur soit revenu ou ait fermé la page, seul l'état lu
      // auprès de l'API compte (le webhook a pu arriver entre-temps).
      const etat = await attendreConfirmation(commande.id, retour === 'retour' ? {} : { essais: 1 });
      if (etat.etat !== 'en_attente_paiement') {
        setMessage({ type: 'info', texte: 'Paiement confirmé. Votre reçu est dans l’onglet Reçus.' });
      } else if (retour === 'retour') {
        setMessage({
          type: 'info',
          texte: 'Paiement en cours de confirmation. Tirez pour actualiser dans quelques instants.',
        });
      } else {
        setMessage({ type: 'info', texte: 'Paiement non effectué.' });
      }
    } catch (e) {
      setMessage({ type: 'erreur', texte: messagePourErreur(e) });
    } finally {
      setEnCours(null);
      void charger();
    }
  }

  return (
    <ScrollView
      contentContainerStyle={styles.page}
      refreshControl={<RefreshControl refreshing={chargement} onRefresh={actualiser} />}
    >
      <View style={styles.carte}>
        <Text accessibilityRole="header" style={styles.titre}>
          Paiement
        </Text>
        <Text style={styles.texte}>
          Les données de carte sont saisies dans le module sécurisé de Hyperswitch, dans votre
          navigateur. Elles ne passent ni par l’application ni par nos serveurs.
        </Text>
        {message && (
          <Text
            accessibilityRole={message.type === 'erreur' ? 'alert' : undefined}
            style={message.type === 'erreur' ? styles.erreur : styles.info}
          >
            {message.texte}
          </Text>
        )}
        {commandes === null && !message && <Text style={styles.texte}>Chargement…</Text>}
        {commandes?.length === 0 && (
          <Text style={styles.texte}>Aucune commande en attente de paiement.</Text>
        )}
        {commandes?.map((c) => (
          <View key={c.id} style={{ gap: 8, paddingTop: 8 }}>
            <Text style={styles.label}>{c.offre.intitule}</Text>
            <Text style={styles.texte}>
              {c.perimetre_valeur} · {formaterMontant(c.montant_centimes, c.devise)}
            </Text>
            <Bouton
              titre={enCours === c.id ? 'Paiement en cours…' : 'Payer'}
              inactif={enCours !== null}
              onPress={() => void payer(c)}
            />
          </View>
        ))}
      </View>
    </ScrollView>
  );
}
