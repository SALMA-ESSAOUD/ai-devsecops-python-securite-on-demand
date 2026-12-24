/**
 * Validation du périmètre d'une commande (OWASP M4).
 *
 * Mêmes règles que le site web. C'est un confort de saisie : l'API revalide
 * tout et reste la seule à décider.
 */
export type TypePerimetre = 'domaine' | 'adresse_ip';

export const PERIMETRE_MAX = 253;

// Libellé par libellé, sans quantificateurs imbriqués : pas de ReDoS possible.
const LIBELLE = /^[a-z0-9-]{1,63}$/;
const TLD = /^[a-z]{2,63}$/;
const OCTET = /^(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/;
const IPV6 = /^[0-9a-f:.]+$/;

function domaineValide(v: string): boolean {
  if (v.length < 4 || v.length > PERIMETRE_MAX) return false;
  const libelles = v.split('.');
  const tld = libelles.pop() ?? '';
  return (
    libelles.length > 0 &&
    TLD.test(tld) &&
    libelles.every((l) => LIBELLE.test(l) && !l.startsWith('-') && !l.endsWith('-'))
  );
}

function ipv4Valide(v: string): boolean {
  const octets = v.split('.');
  return octets.length === 4 && octets.every((o) => OCTET.test(o));
}

const estControle = (c: string) => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127;

/** Message à afficher, ou null si la saisie peut partir vers l'API. */
export function erreurPerimetre(type: TypePerimetre, valeur: string): string | null {
  if ([...valeur].some(estControle)) return 'Caractère non autorisé.';
  const v = valeur.trim().toLowerCase();
  if (!v) return 'Le périmètre est obligatoire.';
  if (type === 'domaine') {
    const domaine = v.replace(/\.$/, '');
    if (domaine === 'localhost' || /\.(localhost|local|internal)$/.test(domaine)) {
      return 'Ce domaine n’est pas un périmètre autorisé.';
    }
    return domaineValide(domaine) ? null : 'Nom de domaine invalide.';
  }
  return ipv4Valide(v) || (v.includes(':') && IPV6.test(v)) ? null : 'Adresse IP invalide.';
}
