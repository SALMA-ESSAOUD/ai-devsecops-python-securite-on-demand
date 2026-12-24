import { Tabs } from 'expo-router';
import { useEffect } from 'react';
import { ActivityIndicator, View } from 'react-native';

import { AuthProvider, useSession } from '../src/auth/AuthContext';
import { effacerRapports } from '../src/missions/rapport';
import { couleurs } from '../src/ui/theme';

function Navigation() {
  const { etat } = useSession();
  // Déconnexion ou session expirée : aucun rapport ne reste sur le téléphone (M6).
  useEffect(() => {
    if (etat === 'deconnecte') effacerRapports();
  }, [etat]);
  if (etat === 'chargement') {
    return (
      <View style={{ flex: 1, justifyContent: 'center', backgroundColor: couleurs.fond }}>
        <ActivityIndicator accessibilityLabel="Chargement" color="#ffffff" size="large" />
      </View>
    );
  }
  const connecte = etat === 'connecte';
  // Confort d'affichage : c'est l'API qui refuse l'accès sans jeton valide.
  return (
    <Tabs>
      <Tabs.Screen name="index" options={{ href: null }} />
      <Tabs.Protected guard={!connecte}>
        <Tabs.Screen name="connexion" options={{ title: 'Connexion' }} />
      </Tabs.Protected>
      <Tabs.Protected guard={connecte}>
        <Tabs.Screen name="catalogue" options={{ title: 'Catalogue' }} />
        <Tabs.Screen name="commandes" options={{ title: 'Commandes' }} />
        <Tabs.Screen name="paiement" options={{ title: 'Paiement' }} />
        <Tabs.Screen name="recus" options={{ title: 'Reçus' }} />
        <Tabs.Screen name="compte" options={{ title: 'Compte' }} />
      </Tabs.Protected>
    </Tabs>
  );
}

export default function Layout() {
  return (
    <AuthProvider>
      <Navigation />
    </AuthProvider>
  );
}
