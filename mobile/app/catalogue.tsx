import { useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  TextInput,
  View,
} from 'react-native';

import { creerCommande, listerOffres, messageErreur, type Offre } from '../src/missions/api';
import { erreurPerimetre, PERIMETRE_MAX, type TypePerimetre } from '../src/missions/perimetre';
import { formaterMontant } from '../src/payments/api';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

const TYPES: { valeur: TypePerimetre; libelle: string; exemple: string }[] = [
  { valeur: 'domaine', libelle: 'Nom de domaine', exemple: 'exemple-fictif.com' },
  { valeur: 'adresse_ip', libelle: 'Adresse IP', exemple: '203.0.113.10' },
];

/** Le prix affiché vient de l'API ; il n'est jamais renvoyé avec la commande. */
function NouvelleCommande({ offre, fermer }: { offre: Offre; fermer: () => void }) {
  const router = useRouter();
  const [type, setType] = useState<TypePerimetre>('domaine');
  const [valeur, setValeur] = useState('');
  const [engagement, setEngagement] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [creee, setCreee] = useState(false);

  async function valider() {
    const locale = erreurPerimetre(type, valeur);
    setErreur(locale);
    if (locale) return;
    setEnvoi(true);
    try {
      await creerCommande(offre.id, type, valeur);
      setCreee(true);
    } catch (e) {
      setErreur(messageErreur(e, 'commander'));
    } finally {
      setEnvoi(false);
    }
  }

  if (creee) {
    return (
      <View style={styles.carte}>
        <Text accessibilityRole="header" style={styles.titre}>
          Commande enregistrée
        </Text>
        <Text style={styles.info}>La mission démarre après le paiement.</Text>
        <Bouton
          titre="Payer"
          onPress={() => {
            fermer();
            router.navigate('/paiement');
          }}
        />
        <Pressable accessibilityRole="button" onPress={fermer} style={styles.lien}>
          <Text style={styles.lienTexte}>Retour au catalogue</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <View style={styles.carte}>
      <Text accessibilityRole="header" style={styles.titre}>
        {offre.intitule}
      </Text>
      <Text style={styles.label}>{formaterMontant(offre.prix_centimes, offre.devise)}</Text>
      {erreur && (
        <Text accessibilityRole="alert" style={styles.erreur}>
          {erreur}
        </Text>
      )}
      <Text style={styles.label}>Périmètre à tester</Text>
      {TYPES.map((t) => (
        <Pressable
          key={t.valeur}
          accessibilityRole="radio"
          accessibilityState={{ checked: type === t.valeur }}
          onPress={() => {
            setType(t.valeur);
            setErreur(null);
          }}
          style={{ minHeight: 48, justifyContent: 'center' }}
        >
          <Text style={styles.texte}>
            {type === t.valeur ? '●' : '○'} {t.libelle}
          </Text>
        </Pressable>
      ))}
      <TextInput
        accessibilityLabel="Périmètre à tester"
        style={styles.champ}
        value={valeur}
        onChangeText={setValeur}
        placeholder={TYPES.find((t) => t.valeur === type)?.exemple}
        maxLength={PERIMETRE_MAX}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="off"
      />
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: engagement }}
        onPress={() => setEngagement(!engagement)}
        style={{ minHeight: 48, justifyContent: 'center' }}
      >
        <Text style={styles.texte}>
          {engagement ? '☑' : '☐'} Je certifie être autorisé à faire tester ce périmètre.
        </Text>
      </Pressable>
      <Bouton
        titre={envoi ? 'Envoi…' : 'Valider la commande'}
        inactif={envoi || !engagement}
        onPress={() => void valider()}
      />
      <Pressable accessibilityRole="button" onPress={fermer} style={styles.lien}>
        <Text style={styles.lienTexte}>Annuler</Text>
      </Pressable>
    </View>
  );
}

export default function Catalogue() {
  const [offres, setOffres] = useState<Offre[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);
  const [choisie, setChoisie] = useState<Offre | null>(null);

  const charger = useCallback(
    () =>
      listerOffres()
        .then((o) => {
          setOffres(o);
          setErreur(null);
        })
        .catch((e) => setErreur(messageErreur(e, 'charger'))),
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
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
      <ScrollView
        contentContainerStyle={[styles.page, { gap: 16 }]}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={chargement} onRefresh={actualiser} />}
      >
        {choisie ? (
          <NouvelleCommande offre={choisie} fermer={() => setChoisie(null)} />
        ) : (
          <>
            {erreur && (
              <Text accessibilityRole="alert" style={styles.erreur}>
                {erreur}
              </Text>
            )}
            {!offres && !erreur && <Text style={styles.info}>Chargement…</Text>}
            {offres?.length === 0 && (
              <Text style={styles.info}>Aucune prestation disponible.</Text>
            )}
            {offres?.map((o) => (
              <View key={o.id} style={styles.carte}>
                <Text accessibilityRole="header" style={styles.titre}>
                  {o.intitule}
                </Text>
                <Text style={styles.texte}>{o.description}</Text>
                <Text style={styles.label}>
                  {formaterMontant(o.prix_centimes, o.devise)} · {o.duree_jours} jours
                </Text>
                <Bouton titre="Commander" onPress={() => setChoisie(o)} />
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
