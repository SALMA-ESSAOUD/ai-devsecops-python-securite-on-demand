import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View } from 'react-native';

import { ApiError } from '../src/api/client';
import { useSession } from '../src/auth/AuthContext';
import { messageErreur } from '../src/auth/api';
import { Bouton } from '../src/ui/Bouton';
import { styles } from '../src/ui/theme';

export default function Connexion() {
  const { seConnecter, validerCode, expiree } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  // Ticket de la deuxième étape : en mémoire uniquement, jamais enregistré.
  const [mfaJeton, setMfaJeton] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  async function envoyer(action: () => Promise<void>, etape: 'motdepasse' | 'code') {
    if (envoi) return;
    setErreur(null);
    setEnvoi(true);
    try {
      await action();
    } catch (e) {
      setErreur(messageErreur(e, etape));
      setCode('');
      // Ticket expiré (5 min) : il faut ressaisir le mot de passe.
      if (etape === 'code' && e instanceof ApiError && e.status === 401) setMfaJeton(null);
    } finally {
      setEnvoi(false);
    }
  }

  const envoyerMotDePasse = () =>
    envoyer(async () => {
      const ticket = await seConnecter(email.trim(), password);
      setPassword('');
      setMfaJeton(ticket);
    }, 'motdepasse');

  const envoyerCode = () =>
    envoyer(async () => {
      if (mfaJeton) await validerCode(mfaJeton, code);
    }, 'code');

  function revenir() {
    setMfaJeton(null);
    setCode('');
    setErreur(null);
  }

  const motDePassePret = email.trim() !== '' && password !== '' && !envoi;
  const codePret = code.length === 6 && !envoi;

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
      <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
        <View style={styles.carte}>
          <Text accessibilityRole="header" style={styles.titre}>
            {mfaJeton ? 'Vérification en deux étapes' : 'Connexion'}
          </Text>

          {expiree && !mfaJeton && !erreur && (
            <Text style={styles.info}>Votre session a expiré. Reconnectez-vous.</Text>
          )}
          {erreur && (
            <Text accessibilityRole="alert" style={styles.erreur}>
              {erreur}
            </Text>
          )}

          {mfaJeton ? (
            <>
              <Text style={styles.texte}>
                Saisissez le code à 6 chiffres affiché par votre application d’authentification.
              </Text>
              <TextInput
                key="code"
                accessibilityLabel="Code à 6 chiffres"
                style={styles.champ}
                value={code}
                onChangeText={(t) => setCode(t.replace(/\D/g, '').slice(0, 6))}
                keyboardType="number-pad"
                autoComplete="one-time-code"
                textContentType="oneTimeCode"
                autoFocus
                onSubmitEditing={() => codePret && envoyerCode()}
              />
              <Bouton
                titre={envoi ? 'Vérification…' : 'Valider'}
                inactif={!codePret}
                onPress={envoyerCode}
              />
              <Pressable accessibilityRole="button" onPress={revenir} style={styles.lien}>
                <Text style={styles.lienTexte}>Revenir à la connexion</Text>
              </Pressable>
            </>
          ) : (
            <>
              <Text style={styles.label}>Adresse e-mail</Text>
              <TextInput
                key="email"
                accessibilityLabel="Adresse e-mail"
                style={styles.champ}
                value={email}
                onChangeText={setEmail}
                keyboardType="email-address"
                autoCapitalize="none"
                autoCorrect={false}
                autoComplete="email"
              />
              <Text style={styles.label}>Mot de passe</Text>
              <TextInput
                key="motdepasse"
                accessibilityLabel="Mot de passe"
                style={styles.champ}
                value={password}
                onChangeText={setPassword}
                secureTextEntry
                autoCapitalize="none"
                autoCorrect={false}
                autoComplete="current-password"
                onSubmitEditing={() => motDePassePret && envoyerMotDePasse()}
              />
              <Bouton
                titre={envoi ? 'Connexion…' : 'Se connecter'}
                inactif={!motDePassePret}
                onPress={envoyerMotDePasse}
              />
            </>
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
