# Regarder hors de la maison

*[English version](AWAY.md)*

Le serveur Luciole est fait pour votre réseau à la maison. Pour vous en servir depuis l'extérieur (l'appli
téléphone en 4G, un ordinateur portable en vacances), **passez par un VPN** : un tunnel privé et chiffré qui remet
votre appareil « à la maison ». N'ouvrez jamais le port du serveur (8765) sur Internet dans votre box.

Deux choix courants :

- **WireGuard sur votre box**, si elle sait le faire (FRITZ!Box, certains Asus, OpenWrt, pfSense…). Rien à
  installer à la maison, l'appli du téléphone est gratuite.
- **Tailscale**, si votre box ne sait pas : un petit programme sur la machine du serveur et sur le téléphone, rien à
  régler sur la box.

## WireGuard sur une FRITZ!Box

1. Dans la FRITZ!Box, ouvrez **Internet › Autorisations d'accès › VPN (WireGuard)** et ajoutez une connexion pour
   **un appareil individuel** (votre téléphone).
2. La box affiche un **code QR**. Gardez-le pour vous : il ouvre tout votre réseau.
3. Sur le téléphone, installez l'appli **WireGuard**, touchez **+**, **Scanner depuis un code QR**, et scannez-le.
4. Pour essayer : coupez le Wi-Fi, restez en 4G, activez le tunnel et ouvrez `http://192.168.1.1` (l'adresse de
   votre box) dans le navigateur du téléphone. Si la page de la box s'ouvre, le tunnel fonctionne.

Dans l'appli Luciole du téléphone, l'adresse **À la maison** suffit alors : à travers le tunnel, le téléphone
atteint le serveur à son adresse habituelle. Laissez **À l'extérieur** vide.

### Si la FRITZ!Box est derrière la box de votre fournisseur

Beaucoup de maisons ont deux boîtiers : le modem du fournisseur (Proximus, VOO, BASE, Telenet, Orange…) et,
derrière lui, une FRITZ!Box ou un autre routeur. Dans ce cas, le tunnel marche sur le Wi-Fi de la maison mais
**pas en 4G**, parce que la connexion s'arrête à la box du fournisseur. Deux choses à régler :

**1. Envoyer le port WireGuard vers la FRITZ!Box.**
Le port est le nombre après les `:` de la ligne **Point de terminaison** du tunnel, dans l'appli WireGuard (par
exemple `51820`). Dans la box du fournisseur (souvent sur sa page web ou dans votre espace client, rubrique
« redirection de ports » ou « port forwarding »), ajoutez une règle :

- protocole **UDP**, port externe et port interne : ce nombre ;
- destination : l'adresse de la FRITZ!Box **côté box du fournisseur**, affichée dans la FRITZ!Box sous
  **Internet › Moniteur en ligne** (par exemple `192.168.0.10`).

N'envoyez que ce port UDP : pas de « DMZ », et jamais le port 8765.

Pour que cette adresse ne change pas, vous pouvez la fixer dans la FRITZ!Box : **Internet › Données d'accès ›
Modifier les réglages de connexion**, IPv4 réglée à la main (même adresse, masque `255.255.255.0`, passerelle et
DNS : l'adresse de la box du fournisseur).

**2. Prendre un nom qui suit votre adresse publique.**
Derrière une autre box, la FRITZ!Box ne connaît que son adresse privée, et son nom **MyFRITZ!** mène à cette
adresse privée : inutile depuis l'extérieur. Prenez plutôt un service de DNS dynamique, par exemple **DuckDNS**
(gratuit) :

1. Sur duckdns.org, connectez-vous, choisissez un sous-domaine et notez votre **token** (un secret : gardez-le
   pour vous).
2. Dans la FRITZ!Box, **Internet › Autorisations d'accès › DynDNS**, cochez **Utiliser DynDNS**, fournisseur
   **Personnalisé** :
   - URL de mise à jour : `https://www.duckdns.org/update?domains=VOTRENOM&token=VOTRETOKEN` (sans `ip=` :
     DuckDNS prend alors l'adresse publique d'où vient la mise à jour) ;
   - nom de domaine : `VOTRENOM.duckdns.org` ; nom d'utilisateur et mot de passe : `none`.
3. Dans l'appli WireGuard, mettez comme **Point de terminaison** du tunnel `VOTRENOM.duckdns.org:` suivi du port.

Pour vérifier : `getent ahosts VOTRENOM.duckdns.org` sur un ordinateur de la maison doit donner la même adresse
que `curl -4 ifconfig.me`.

## Tailscale

1. Installez Tailscale sur la machine du serveur Luciole (pour un conteneur Proxmox, voyez la documentation de
   Tailscale sur `/dev/net/tun`) et sur le téléphone, avec le même compte.
2. Dans l'appli Tailscale, notez l'adresse de la machine du serveur (elle commence par `100.`).
3. Dans l'appli Luciole du téléphone, mettez cette adresse dans **À l'extérieur**, par exemple
   `100.101.102.103:8765`.

## Les autres applis

- **La page web** fonctionne de la même façon à travers le VPN, à l'adresse habituelle.
- **Les applis TV** restent à la maison : elles n'ont besoin de rien de tout ça.
