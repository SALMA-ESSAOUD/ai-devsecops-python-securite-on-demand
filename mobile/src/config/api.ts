import Constants from 'expo-constants';
const raw = process.env.EXPO_PUBLIC_API_BASE_URL ?? Constants.expoConfig?.extra?.apiBaseUrl;
if (!raw) throw new Error('EXPO_PUBLIC_API_BASE_URL manquante');
const url = new URL(raw);
if (url.protocol !== 'https:') throw new Error('HTTPS seulement (OWASP M5)');
export const API_BASE_URL = url.origin;
