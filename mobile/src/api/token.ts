import * as SecureStore from 'expo-secure-store';

// P1 (OWASP M1/M9) : les jetons ne vont QUE dans le stockage sécurisé du
// système (Keystore Android, Keychain iOS), jamais dans AsyncStorage, un
// fichier ou un log.
const CLE_ACCES = 'access_token';
const CLE_REFRESH = 'refresh_token';

// Lisible seulement téléphone déverrouillé, et exclu des sauvegardes et
// transferts vers un autre appareil.
const OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

export const getToken = () => SecureStore.getItemAsync(CLE_ACCES, OPTIONS);
export const getRefreshToken = () => SecureStore.getItemAsync(CLE_REFRESH, OPTIONS);

export async function saveTokens(access: string, refresh: string): Promise<void> {
  // Le refresh d'abord : après une rotation l'ancien est déjà révoqué par
  // l'API, c'est donc le jeton à ne pas perdre si l'app est interrompue.
  await SecureStore.setItemAsync(CLE_REFRESH, refresh, OPTIONS);
  await SecureStore.setItemAsync(CLE_ACCES, access, OPTIONS);
}

export async function clearTokens(): Promise<void> {
  await Promise.all([
    SecureStore.deleteItemAsync(CLE_ACCES, OPTIONS),
    SecureStore.deleteItemAsync(CLE_REFRESH, OPTIONS),
  ]);
}
