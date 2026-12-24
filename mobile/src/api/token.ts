import * as SecureStore from 'expo-secure-store';
// P1: jetons uniquement en stockage sécurisé, jamais AsyncStorage (M1/M9)
export const saveToken=(t:string)=>SecureStore.setItemAsync('access_token',t);
export const getToken=()=>SecureStore.getItemAsync('access_token');
export const clearToken=()=>SecureStore.deleteItemAsync('access_token');
