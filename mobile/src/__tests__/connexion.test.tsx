import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';

import Compte from '../../app/compte';
import Connexion from '../../app/connexion';
import { ApiError, ecouterSessionExpiree } from '../api/client';
import { getRefreshToken } from '../api/token';
import { AuthProvider, useSession } from '../auth/AuthContext';
import * as auth from '../auth/api';

jest.mock('../api/token', () => ({ getRefreshToken: jest.fn(), clearTokens: jest.fn() }));
jest.mock('../api/client', () => ({
  ...jest.requireActual('../api/client'),
  ecouterSessionExpiree: jest.fn(() => () => undefined),
}));
jest.mock('../config/api', () => ({ API_BASE_URL: 'https://api.test' }));
jest.mock('../auth/api', () => ({
  ...jest.requireActual('../auth/api'),
  connexion: jest.fn(),
  connexionMfa: jest.fn(),
  deconnexion: jest.fn(),
  moi: jest.fn(),
}));

const api = jest.mocked(auth);

/** Même règle d'affichage que app/_layout.tsx, sans la navigation native. */
function App() {
  const { etat } = useSession();
  if (etat === 'chargement') return <Text>chargement</Text>;
  return etat === 'connecte' ? <Compte /> : <Connexion />;
}

async function ouvrir(refresh: string | null = null) {
  jest.mocked(getRefreshToken).mockResolvedValue(refresh);
  api.moi.mockResolvedValue({ id: '1', email: 'client@exemple.test', role: 'client' });
  await render(
    <AuthProvider>
      <App />
    </AuthProvider>,
  );
}

async function saisirMotDePasse() {
  await fireEvent.changeText(await screen.findByLabelText('Adresse e-mail'), ' client@exemple.test ');
  await fireEvent.changeText(screen.getByLabelText('Mot de passe'), 'Secret123');
  await fireEvent.press(screen.getByText('Se connecter'));
}

test('connexion sans MFA : le compte s’affiche', async () => {
  api.connexion.mockResolvedValue(null);
  await ouvrir();
  await saisirMotDePasse();
  expect(api.connexion).toHaveBeenCalledWith('client@exemple.test', 'Secret123');
  expect(await screen.findByText('client@exemple.test')).toBeTruthy();
});

test('connexion avec MFA : code demandé, puis session ouverte', async () => {
  api.connexion.mockResolvedValue('ticket');
  await ouvrir();
  await saisirMotDePasse();
  const champ = await screen.findByLabelText('Code à 6 chiffres');
  await fireEvent.changeText(champ, '12a34 567');
  expect(champ.props.value).toBe('123456');
  await fireEvent.press(screen.getByText('Valider'));
  expect(api.connexionMfa).toHaveBeenCalledWith('ticket', '123456');
  expect(await screen.findByText('Mon compte')).toBeTruthy();
});

test('ticket MFA expiré : retour au mot de passe avec une explication', async () => {
  api.connexion.mockResolvedValue('ticket');
  api.connexionMfa.mockRejectedValue(new ApiError(401, 'x'));
  await ouvrir();
  await saisirMotDePasse();
  await fireEvent.changeText(await screen.findByLabelText('Code à 6 chiffres'), '123456');
  await fireEvent.press(screen.getByText('Valider'));
  expect(await screen.findByText(/Session de connexion expirée/)).toBeTruthy();
  expect(screen.getByLabelText('Mot de passe').props.value).toBe('');
});

test('mauvais mot de passe : message neutre, champ masqué', async () => {
  api.connexion.mockRejectedValue(new ApiError(400, 'x'));
  await ouvrir();
  await saisirMotDePasse();
  expect(await screen.findByText('Identifiants incorrects.')).toBeTruthy();
  expect(screen.getByLabelText('Mot de passe').props.secureTextEntry).toBe(true);
});

test('au lancement avec une session, pas de mot de passe demandé ; déconnexion', async () => {
  await ouvrir('r1');
  expect(await screen.findByText('Mon compte')).toBeTruthy();
  await fireEvent.press(screen.getByText('Se déconnecter'));
  expect(api.deconnexion).toHaveBeenCalled();
  expect(await screen.findByText('Se connecter')).toBeTruthy();
});

test('session expirée : retour à la connexion avec un message', async () => {
  await ouvrir('r1');
  await screen.findByText('Mon compte');
  const prevenir = jest.mocked(ecouterSessionExpiree).mock.calls[0][0];
  prevenir();
  await waitFor(() => expect(screen.getByText(/Votre session a expiré/)).toBeTruthy());
});
