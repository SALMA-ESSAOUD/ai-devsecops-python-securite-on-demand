"""Génère la liste des mots de passe interdits (ASVS 5.0 V6.2.4).

Source : SecLists (licence MIT), commit c205c36a, fichier
Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt,
classé du plus fréquent au moins fréquent. On garde les 20 000 premiers de
12 caractères ou plus, notre longueur minimale : les plus courts sont déjà
refusés. Le fichier est compressé, comme celui de Django.

Usage, depuis la racine du dépôt :
    python docs/asvs/generer_liste_mots_de_passe.py <fichier source>
"""
import gzip
import hashlib
import sys
from pathlib import Path

EMPREINTE = "424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51"
SORTIE = Path("backend/apps/auth/mots_de_passe_longs.txt.gz")
NOMBRE = 20_000

contenu = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(contenu).hexdigest() != EMPREINTE:
    sys.exit("Empreinte inattendue : ce n'est pas la version de référence.")

mots = (ligne.strip().lower() for ligne in contenu.decode("utf-8").splitlines())
# dict.fromkeys : sans doublon, dans l'ordre de fréquence.
longs = list(dict.fromkeys(m for m in mots if 12 <= len(m) <= 128))[:NOMBRE]
# mtime=0 : le même contenu donne toujours le même fichier.
SORTIE.write_bytes(gzip.compress("\n".join(longs).encode("utf-8"), mtime=0))
print(f"{len(longs)} mots de passe écrits dans {SORTIE}")
