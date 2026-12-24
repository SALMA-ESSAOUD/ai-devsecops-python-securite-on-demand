/**
 * Rapport de mission sur le téléphone (P3, OWASP M6).
 *
 * Le PDF décrit les failles d'un client. Il reste dans le cache privé de l'app,
 * illisible par les autres applications et exclu des sauvegardes. Il n'est
 * jamais écrit dans Téléchargements ni sur la carte SD, et il est effacé à la
 * fermeture de la session.
 */
import { Directory, File, Paths } from 'expo-file-system';

import { apiFetch, apiFichier } from '../api/client';
import { uuid } from '../payments/api';
import type { Rapport } from './api';

const LIEN = /^\/api\/rapports\/telecharger\/[A-Za-z0-9_-]{20,128}\/$/;
const ENTETE_PDF = '%PDF-';

const dossier = () => new Directory(Paths.cache, 'rapports');

/** Efface tous les rapports du téléphone (déconnexion, session expirée). */
export function effacerRapports(): void {
  try {
    const d = dossier();
    if (d.exists) d.delete();
  } catch {
    // Ne jamais bloquer la déconnexion ; nouvel essai au prochain lancement.
  }
}

/**
 * Télécharge le rapport par le lien à usage unique de l'API, puis vérifie que
 * c'est bien un PDF et que son empreinte est celle annoncée par l'API.
 */
export async function telechargerRapport(commandeId: string, rapport: Rapport): Promise<File> {
  const id = uuid(commandeId);
  const { url } = await apiFetch<{ url: string }>(`/api/rapports/commandes/${id}/lien/`, {
    method: 'POST',
  });
  // On ne suit qu'un lien de téléchargement de notre propre API.
  if (!LIEN.test(url)) throw new Error('Lien de téléchargement invalide');

  const contenu = await apiFichier(url, 'application/pdf');
  if (String.fromCharCode(...contenu.subarray(0, ENTETE_PDF.length)) !== ENTETE_PDF) {
    throw new Error('Le fichier reçu n’est pas un PDF');
  }

  dossier().create({ intermediates: true, idempotent: true });
  // Nom construit par l'app : celui envoyé par le serveur n'est qu'affiché.
  const fichier = new File(dossier(), `rapport-${id}.pdf`);
  try {
    await fichier.write(contenu);
    const empreinte = await fichier.digest('SHA-256');
    if (empreinte.toLowerCase() !== rapport.empreinte_sha256.toLowerCase()) {
      throw new Error('Empreinte du rapport incorrecte');
    }
  } catch (e) {
    if (fichier.exists) fichier.delete();
    throw e;
  }
  return fichier;
}

/** Ouvre le PDF dans le lecteur du téléphone. Faux si aucun n'est installé. */
export async function ouvrirRapport(fichier: File): Promise<boolean> {
  const options = { mimeType: 'application/pdf' };
  if (!(await File.canPreview(fichier, options))) return false;
  await File.preview(fichier, { ...options, title: 'Rapport de mission' });
  return true;
}
