import { useCallback, useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { useSession } from '../src/auth/AuthContext';
import { moi, type Utilisateur } from '../src/auth/api';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

export default function Compte() {
  const { seDeconnecter } = useSession();
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null);
  const [erreur, setErreur] = useState(false);
  const [envoi, setEnvoi] = useState(false);

  const charger = useCallback(() => {
    moi()
      .then((u) => {
        setUtilisateur(u);
        setErreur(false);
      })
      // Session expirée : le contexte ramène déjà à la connexion.
      .catch(() => setErreur(true));
  }, []);

  useEffect(charger, [charger]);

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <View style={styles.carte}>
        <Text accessibilityRole="header" style={styles.titre}>
          Mon compte
        </Text>
        {utilisateur && (
          <>
            <Text style={styles.label}>{utilisateur.email}</Text>
            <Text style={styles.texte}>
              {utilisateur.role === 'admin' ? 'Administrateur' : 'Client'}
            </Text>
          </>
        )}
        {!utilisateur && !erreur && <Text style={styles.texte}>Chargement…</Text>}
        {erreur && (
          <>
            <Text accessibilityRole="alert" style={styles.erreur}>
              Impossible de charger votre compte.
            </Text>
            <Bouton titre="Réessayer" onPress={charger} />
          </>
        )}
        <Bouton
          titre={envoi ? 'Déconnexion…' : 'Se déconnecter'}
          inactif={envoi}
          onPress={() => {
            setEnvoi(true);
            void seDeconnecter();
          }}
        />
      </View>
    </ScrollView>
  );
}
