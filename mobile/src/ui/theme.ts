import { StyleSheet } from 'react-native';

export const couleurs = {
  fond: '#0b1630',
  carte: '#ffffff',
  texte: '#0f172a',
  secondaire: '#475569',
  bordure: '#94a3b8',
  principal: '#1d4ed8',
  erreurFond: '#fde8e8',
  erreur: '#b91c1c',
  infoFond: '#e0f2fe',
  info: '#075985',
};

export const styles = StyleSheet.create({
  page: { flexGrow: 1, justifyContent: 'center', padding: 20, backgroundColor: couleurs.fond },
  carte: { backgroundColor: couleurs.carte, borderRadius: 16, padding: 24, gap: 12 },
  titre: { fontSize: 24, fontWeight: '700', color: couleurs.texte },
  texte: { fontSize: 15, color: couleurs.secondaire },
  label: { fontSize: 15, fontWeight: '600', color: couleurs.texte },
  champ: {
    borderWidth: 1,
    borderColor: couleurs.bordure,
    borderRadius: 8,
    paddingHorizontal: 12,
    minHeight: 48,
    fontSize: 16,
    color: couleurs.texte,
  },
  bouton: {
    minHeight: 48,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: couleurs.principal,
  },
  boutonInactif: { opacity: 0.5 },
  boutonTexte: { color: '#ffffff', fontSize: 16, fontWeight: '600' },
  lien: { minHeight: 48, alignItems: 'center', justifyContent: 'center' },
  lienTexte: { color: couleurs.principal, fontSize: 15 },
  erreur: { backgroundColor: couleurs.erreurFond, color: couleurs.erreur, padding: 12, borderRadius: 8 },
  info: { backgroundColor: couleurs.infoFond, color: couleurs.info, padding: 12, borderRadius: 8 },
});
