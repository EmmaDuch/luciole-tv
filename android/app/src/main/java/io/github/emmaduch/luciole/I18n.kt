package io.github.emmaduch.luciole

import java.util.Locale

/*
 * Langue de l'application : celle du téléphone. Français si le téléphone est en français, anglais sinon
 * (comme l'appli de la TV). Les textes sont écrits en français dans le code et passent par tr() :
 *   tr("Reprendre ({d} restantes)", "d" to "1 h 20")
 * Les messages d'erreur que le serveur renvoie lui-même restent dans sa langue.
 */
val FRENCH: Boolean = Locale.getDefault().language == "fr"

private val EN = mapOf(
    // onglets, en-têtes
    "Accueil" to "Home",
    "Direct" to "Live",
    "Films" to "Movies",
    "Séries" to "Series",
    "Bibliothèque" to "Library",
    "Recherche" to "Search",
    "Réglages" to "Settings",
    "Retour" to "Back",
    "TV en direct" to "Live TV",
    "Film" to "Movie",
    "Série" to "Series",
    // accueil
    "À L'AFFICHE" to "FEATURED",
    "Continuer" to "Continue watching",
    "Vos chaînes" to "Your channels",
    "Nouveaux films" to "New movies",
    "Nouvelles séries" to "New series",
    "{d} restantes" to "{d} left",
    // listes
    "Toutes" to "All",
    "Tout" to "All",
    "Tous les films" to "All movies",
    "Toutes les séries" to "All series",
    "Aucune chaîne dans cette catégorie." to "No channels in this category.",
    "Rien dans cette catégorie." to "Nothing in this category.",
    "Pas de guide" to "No guide",
    "Réessayer" to "Try again",
    // fiches
    "Regarder" to "Watch",
    "Reprendre ({d} restantes)" to "Resume ({d} left)",
    "Reprendre {e}" to "Resume {e}",
    "Depuis le début" to "From the beginning",
    "Réalisation : {n}" to "Directed by {n}",
    "Avec {n}" to "With {n}",
    "{n} saison(s)" to "{n} season(s)",
    "Saison {n}" to "Season {n}",
    "Bonus" to "Extras",
    "S{s} · É{e}" to "S{s} · E{e}",
    // bibliothèque
    "Ajouter à la Bibliothèque" to "Add to Library",
    "Dans la Bibliothèque · {c}" to "In your Library · {c}",
    "Retirer de la Bibliothèque" to "Remove from Library",
    "Ajouté à « {c} »" to "Added to “{c}”",
    "« {n} » retiré de la Bibliothèque" to "“{n}” removed from your Library",
    "Aucun film dans votre Bibliothèque. Sur la fiche d'un film, choisissez « Ajouter à la Bibliothèque »." to
        "No movies in your Library yet. On a movie's page, choose “Add to Library”.",
    "Aucune série dans votre Bibliothèque. Sur la fiche d'une série, choisissez « Ajouter à la Bibliothèque »." to
        "No series in your Library yet. On a series' page, choose “Add to Library”.",
    // recherche
    "Chaîne, programme, film, série…" to "Channel, programme, movie, series…",
    "Tapez au moins deux lettres." to "Type at least two letters.",
    "Rien trouvé pour « {q} »." to "Nothing found for “{q}”.",
    "TV en direct ({n})" to "Live TV ({n})",
    "Programmes TV ({n})" to "TV programmes ({n})",
    "Films ({n})" to "Movies ({n})",
    "Séries ({n})" to "Series ({n})",
    "Commence à {t} sur {c}" to "Starts at {t} on {c}",
    "Aujourd'hui" to "Today",
    "Demain" to "Tomorrow",
    "Hier" to "Yesterday",
    "EN COURS · " to "ON NOW · ",
    "REPLAY · " to "CATCH-UP · ",
    // réglages
    "Serveur" to "Server",
    "Connecté à {a} (maison)" to "Connected to {a} (home)",
    "Connecté à {a} (extérieur)" to "Connected to {a} (away)",
    "Maison : {a}" to "Home: {a}",
    "Extérieur : {a}" to "Away: {a}",
    "Changer de serveur" to "Change server",
    "Luciole pour Android {v}" to "Luciole for Android {v}",
    // première connexion
    "Votre serveur Luciole" to "Your Luciole server",
    "L'adresse est celle de la page web de Luciole (par exemple 192.168.1.20:8765)." to
        "The address is the one of Luciole's web page (for example 192.168.1.20:8765).",
    "À la maison" to "At home",
    "À l'extérieur (facultatif)" to "Away from home (optional)",
    "adresse par le VPN" to "address through your VPN",
    "Hors de la maison, Luciole essaie cette adresse : celle du serveur à travers votre VPN (WireGuard de la box, Tailscale…)." to
        "Away from home, Luciole tries this address: the server's address through your VPN (your router's WireGuard, Tailscale…).",
    "Mot de passe du serveur (s'il en a un)" to "Server password (if it has one)",
    "Connexion…" to "Connecting…",
    "✓ Connecté (Luciole {v})" to "✓ Connected (Luciole {v})",
    "Connexion impossible : {e}" to "Cannot connect: {e}",
    "Se connecter" to "Connect",
    "Impossible de joindre le serveur Luciole : {e}.\n\nÀ l'extérieur de la maison, activez d'abord votre VPN." to
        "Cannot reach the Luciole server: {e}.\n\nAway from home, turn on your VPN first.",
    // erreurs de connexion
    "aucune adresse de serveur" to "no server address",
    "serveur non connecté" to "server not connected",
    "verrouillé par le code parental" to "locked by the parental code",
    "mot de passe du serveur refusé" to "server password refused",
    "erreur {n}" to "error {n}",
    "le serveur ne répond pas" to "the server does not answer",
    "serveur injoignable" to "server unreachable",
    // lecteur
    "lecture impossible" to "cannot play",
    "Lecture impossible : {e}" to "Cannot play: {e}",
    "Épisode suivant : {e}" to "Next episode: {e}",
)

/** Le texte dans la langue du téléphone ; {nom} est remplacé par la valeur donnée. */
fun tr(fr: String, vararg args: Pair<String, Any?>): String {
    var s = if (FRENCH) fr else EN[fr] ?: fr
    for ((k, v) in args) s = s.replace("{$k}", v?.toString() ?: "")
    return s
}

/** Une durée en secondes, comme l'appli de la TV : « 52 min », « 1 h 40 ». */
fun dur(sec: Number): String {
    val m = Math.round(sec.toDouble() / 60).toInt()
    if (m <= 0) return ""
    return if (m < 60) "$m min" else "${m / 60} h ${"%02d".format(m % 60)}"
}

/** Le format des dates et des heures : celui du téléphone. */
val LOCALE: Locale get() = Locale.getDefault()
