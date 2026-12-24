import { Tabs } from 'expo-router';
export default function Layout(){return(<Tabs>
<Tabs.Screen name="connexion" options={{title:'Connexion'}}/>
<Tabs.Screen name="catalogue" options={{title:'Catalogue'}}/>
<Tabs.Screen name="commandes" options={{title:'Commandes'}}/>
<Tabs.Screen name="paiement" options={{title:'Paiement'}}/>
<Tabs.Screen name="recus" options={{title:'Reçus'}}/>
</Tabs>);}
