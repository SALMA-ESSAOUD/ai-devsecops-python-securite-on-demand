import { Pressable, Text } from 'react-native';

import { styles } from './theme';

type Props = { titre: string; onPress: () => void; inactif?: boolean };

export function Bouton({ titre, onPress, inactif = false }: Props) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: inactif }}
      disabled={inactif}
      onPress={onPress}
      style={[styles.bouton, inactif && styles.boutonInactif]}
    >
      <Text style={styles.boutonTexte}>{titre}</Text>
    </Pressable>
  );
}
