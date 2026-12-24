import { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';

import { lireRecu, listerRecus, type Recu } from '../src/payments/api';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

const date = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });

/** Détail relu auprès de l'API : un reçu d'un autre client répond 404 (BOLA). */
function DetailRecu({ id, fermer }: { id: string; fermer: () => void }) {
  const [recu, setRecu] = useState<Recu | null>(null);
  const [erreur, setErreur] = useState(false);

  useEffect(() => {
    lireRecu(id)
      .then(setRecu)
      .catch(() => setErreur(true));
  }, [id]);

  return (
    <View style={styles.carte}>
      <Text accessibilityRole="header" style={styles.titre}>
        Reçu
      </Text>
      {erreur && (
        <Text accessibilityRole="alert" style={styles.erreur}>
          Reçu introuvable.
        </Text>
      )}
      {!recu && !erreur && <Text style={styles.texte}>Chargement…</Text>}
      {recu && (
        <>
          <Text style={styles.label}>{recu.numero}</Text>
          <Text style={styles.texte}>Émis le {date(recu.emis_le)}</Text>
          <Text style={styles.label}>{recu.montant_formate}</Text>
          <Text style={styles.texte}>Référence du paiement : {recu.reference_paiement}</Text>
          <Text style={styles.texte}>Commande : {recu.commande_id}</Text>
        </>
      )}
      <Bouton titre="Retour à la liste" onPress={fermer} />
    </View>
  );
}

export default function Recus() {
  const [recus, setRecus] = useState<Recu[] | null>(null);
  const [erreur, setErreur] = useState(false);
  const [chargement, setChargement] = useState(false);
  const [ouvert, setOuvert] = useState<string | null>(null);

  const charger = useCallback(
    () =>
      listerRecus()
        .then((r) => {
          setRecus(r);
          setErreur(false);
        })
        .catch(() => setErreur(true)),
    [],
  );

  useEffect(() => {
    void charger();
  }, [charger]);

  const actualiser = () => {
    setChargement(true);
    void charger().finally(() => setChargement(false));
  };

  return (
    <ScrollView
      contentContainerStyle={styles.page}
      refreshControl={<RefreshControl refreshing={chargement} onRefresh={actualiser} />}
    >
      {ouvert ? (
        <DetailRecu id={ouvert} fermer={() => setOuvert(null)} />
      ) : (
        <View style={styles.carte}>
          <Text accessibilityRole="header" style={styles.titre}>
            Mes reçus
          </Text>
          {erreur && (
            <Text accessibilityRole="alert" style={styles.erreur}>
              Impossible de charger vos reçus.
            </Text>
          )}
          {recus === null && !erreur && <Text style={styles.texte}>Chargement…</Text>}
          {recus?.length === 0 && <Text style={styles.texte}>Aucun reçu pour le moment.</Text>}
          {recus?.map((r) => (
            <Pressable
              key={r.id}
              accessibilityRole="button"
              accessibilityLabel={`Reçu ${r.numero}, ${r.montant_formate}`}
              onPress={() => setOuvert(r.id)}
              style={{ minHeight: 48, paddingVertical: 8 }}
            >
              <Text style={styles.label}>{r.numero}</Text>
              <Text style={styles.texte}>
                {date(r.emis_le)} · {r.montant_formate}
              </Text>
            </Pressable>
          ))}
        </View>
      )}
    </ScrollView>
  );
}
