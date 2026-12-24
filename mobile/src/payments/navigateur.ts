/**
 * Ouverture du formulaire de carte (P2).
 *
 * L'app ne saisit jamais le numéro de carte : elle ouvre la page de paiement
 * de notre site dans un navigateur sécurisé du système (Custom Tab Android,
 * ASWebAuthenticationSession iOS). Les champs de carte y sont dans l'iframe du
 * SDK Hyperswitch, avec la CSP déjà testée pour le web (T18). Le périmètre PCI
 * DSS reste celui du web (SAQ A).
 *
 * Le client_secret passe dans le fragment de l'URL (#…) : un fragment n'est
 * jamais envoyé au serveur, il n'apparaît donc ni dans les journaux nginx ni
 * dans l'en-tête Referer. La page l'efface de la barre d'adresse dès sa
 * lecture. Ce secret ne permet que de régler cette commande, à son montant
 * fixé par le serveur.
 */
import * as WebBrowser from 'expo-web-browser';

import { API_BASE_URL } from '../config/api';
import { uuid } from './api';

/** Adresse de retour fixe : jamais lue dans une réponse ou une URL (pas de redirection ouverte). */
export const RETOUR_APP = 'secondemand://paiement';

const SECRET = /^pay_[A-Za-z0-9]+_secret_[A-Za-z0-9]+$/;

export function urlPagePaiement(
  commandeId: string,
  clientSecret: string,
  montantCentimes: number,
  devise: string,
): string {
  if (!SECRET.test(clientSecret)) throw new Error('Réponse de paiement inattendue');
  const fragment = new URLSearchParams({
    cs: clientSecret,
    m: String(Math.trunc(montantCentimes)),
    d: devise.slice(0, 3).toUpperCase(),
  });
  return `${API_BASE_URL}/paiement-mobile/${uuid(commandeId)}#${fragment.toString()}`;
}

/**
 * Ouvre la page et attend le retour dans l'app. Le résultat dit seulement si
 * l'utilisateur est revenu : l'état réel du paiement est relu auprès de l'API.
 */
export async function ouvrirPagePaiement(url: string): Promise<'retour' | 'annule'> {
  const resultat = await WebBrowser.openAuthSessionAsync(url, RETOUR_APP);
  return resultat.type === 'success' ? 'retour' : 'annule';
}
