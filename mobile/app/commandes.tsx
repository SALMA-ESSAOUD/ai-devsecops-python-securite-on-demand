import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';

import {
  lireCommande,
  lireRapport,
  listerCommandes,
  messageErreur,
  rapportAttendu,
  type Commande,
  type Rapport,
} from '../src/missions/api';
import { ouvrirRapport, telechargerRapport } from '../src/missions/rapport';
import { formaterMontant } from '../src/payments/api';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

const date = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });

const etapes = (c: Commande): [string, string | null][] => [
  ['Commande créée', c.created_at],
  ['Payée', c.payee_le],
  ['En cours', c.demarree_le],
  ['Rapport livré', c.livree_le],
  ['Clôturée', c.cloturee_le],
];

function RapportMission({ commandeId, rapport }: { commandeId: string; rapport: Rapport }) {
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  async function ouvrir() {
    setErreur(null);
    setEnvoi(true);
    try {
      const fichier = await telechargerRapport(commandeId, rapport);
      if (!(await ouvrirRapport(fichier))) {
        setErreur('Aucune application ne peut lire les PDF sur ce téléphone.');
      }
    } catch (e) {
      setErreur(messageErreur(e, 'rapport'));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <>
      <Text style={styles.label}>Rapport de mission</Text>
      <Text style={styles.texte}>
        {rapport.nom_fichier}, déposé le {date(rapport.depose_le)}
      </Text>
      <Text style={styles.texte}>
        Document confidentiel : il reste dans l’application et il est effacé à la déconnexion.
      </Text>
      {erreur && (
        <Text accessibilityRole="alert" style={styles.erreur}>
          {erreur}
        </Text>
      )}
      <Bouton
        titre={envoi ? 'Téléchargement…' : 'Ouvrir le rapport'}
        inactif={envoi}
        onPress={() => void ouvrir()}
      />
    </>
  );
}

/** Détail relu auprès de l'API : la commande d'un autre client répond 404. */
function DetailCommande({ id, fermer }: { id: string; fermer: () => void }) {
  const router = useRouter();
  const [commande, setCommande] = useState<Commande | null>(null);
  const [rapport, setRapport] = useState<Rapport | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    lireCommande(id)
      .then(async (c) => {
        setCommande(c);
        if (rapportAttendu(c.etat)) setRapport(await lireRapport(c.id));
      })
      .catch((e) => setErreur(messageErreur(e, 'charger')));
  }, [id]);

  return (
    <View style={styles.carte}>
      <Text accessibilityRole="header" style={styles.titre}>
        {commande?.offre.intitule ?? 'Commande'}
      </Text>
      {erreur && (
        <Text accessibilityRole="alert" style={styles.erreur}>
          {erreur}
        </Text>
      )}
      {!commande && !erreur && <Text style={styles.texte}>Chargement…</Text>}
      {commande && (
        <>
          <Text style={styles.label}>{commande.etat_libelle}</Text>
          <Text style={styles.texte}>Périmètre : {commande.perimetre_valeur}</Text>
          <Text style={styles.texte}>
            Montant : {formaterMontant(commande.montant_centimes, commande.devise)}
          </Text>
          <Text style={styles.label}>Avancement</Text>
          {etapes(commande).map(([libelle, quand]) => (
            <Text key={libelle} style={styles.texte}>
              {quand ? `✓ ${libelle}, le ${date(quand)}` : `○ ${libelle}`}
            </Text>
          ))}
          {commande.etat === 'en_attente_paiement' && (
            <Bouton
              titre="Payer"
              onPress={() => {
                fermer();
                router.navigate('/paiement');
              }}
            />
          )}
          {rapport && <RapportMission commandeId={commande.id} rapport={rapport} />}
        </>
      )}
      <Pressable accessibilityRole="button" onPress={fermer} style={styles.lien}>
        <Text style={styles.lienTexte}>Retour à la liste</Text>
      </Pressable>
    </View>
  );
}

export default function Commandes() {
  const [commandes, setCommandes] = useState<Commande[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);
  const [ouverte, setOuverte] = useState<string | null>(null);

  const charger = useCallback(
    () =>
      listerCommandes()
        .then((c) => {
          setCommandes(c);
          setErreur(null);
        })
        .catch((e) => setErreur(messageErreur(e, 'charger'))),
    [],
  );

  // À chaque retour sur l'onglet : l'état change après un paiement.
  useFocusEffect(
    useCallback(() => {
      void charger();
    }, [charger]),
  );

  const actualiser = () => {
    setChargement(true);
    void charger().finally(() => setChargement(false));
  };

  return (
    <ScrollView
      contentContainerStyle={styles.page}
      refreshControl={<RefreshControl refreshing={chargement} onRefresh={actualiser} />}
    >
      {ouverte ? (
        <DetailCommande id={ouverte} fermer={() => setOuverte(null)} />
      ) : (
        <View style={styles.carte}>
          <Text accessibilityRole="header" style={styles.titre}>
            Mes commandes
          </Text>
          {erreur && (
            <Text accessibilityRole="alert" style={styles.erreur}>
              {erreur}
            </Text>
          )}
          {!commandes && !erreur && <Text style={styles.texte}>Chargement…</Text>}
          {commandes?.length === 0 && (
            <Text style={styles.texte}>Aucune commande pour le moment.</Text>
          )}
          {commandes?.map((c) => (
            <Pressable
              key={c.id}
              accessibilityRole="button"
              accessibilityLabel={`${c.offre.intitule}, ${c.perimetre_valeur}, ${c.etat_libelle}`}
              onPress={() => setOuverte(c.id)}
              style={{ minHeight: 48, paddingVertical: 8 }}
            >
              <Text style={styles.label}>{c.offre.intitule}</Text>
              <Text style={styles.texte}>
                {c.perimetre_valeur} · {c.etat_libelle}
              </Text>
            </Pressable>
          ))}
        </View>
      )}
    </ScrollView>
  );
}
