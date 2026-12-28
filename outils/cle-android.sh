#!/bin/sh
# Crée (une seule fois) la clé qui signe l'application Android, et la confie à GitHub (secrets du dépôt).
# Une même clé pour toutes les versions : sinon le téléphone refuse d'installer les mises à jour.
# À lancer dans le clone du dépôt, avec keytool (paquet jdk-openjdk) et gh connecté.
set -e
DIR="${XDG_CONFIG_HOME:-$HOME/.config}/luciole-android"
KS="$DIR/luciole.jks"
mkdir -p "$DIR"
chmod 700 "$DIR"
if [ -f "$KS" ]; then
  echo "La clé existe déjà : $KS"
  PASS=$(cat "$DIR/motdepasse")
else
  PASS=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  keytool -genkeypair -keystore "$KS" -alias luciole -keyalg RSA -keysize 4096 -validity 36500 \
    -storepass "$PASS" -keypass "$PASS" -dname "CN=Luciole" >/dev/null
  printf '%s' "$PASS" > "$DIR/motdepasse"
  chmod 600 "$KS" "$DIR/motdepasse"
  echo "Clé créée : $KS"
fi
base64 -w0 "$KS" | gh secret set LUCIOLE_KEYSTORE_B64
printf '%s' "$PASS" | gh secret set LUCIOLE_KEYSTORE_PASSWORD
echo "Secrets LUCIOLE_KEYSTORE_B64 et LUCIOLE_KEYSTORE_PASSWORD enregistrés sur GitHub."
echo "Gardez une copie du dossier $DIR : sans cette clé, plus de mise à jour possible de l'appli installée."
