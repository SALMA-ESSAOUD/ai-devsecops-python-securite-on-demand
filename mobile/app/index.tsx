import { Redirect } from 'expo-router';

import { useSession } from '../src/auth/AuthContext';

/** Point d'entrée de l'app : catalogue si connecté, sinon connexion. */
export default function Accueil() {
  const { etat } = useSession();
  return <Redirect href={etat === 'connecte' ? '/catalogue' : '/connexion'} />;
}
