package io.github.emmaduch.luciole.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import io.github.emmaduch.luciole.Api
import io.github.emmaduch.luciole.Data
import io.github.emmaduch.luciole.tr
import kotlinx.coroutines.launch

/** Première ouverture : l'écran de connexion ; ensuite l'application. */
@Composable
fun LucioleRoot() {
    var configured by remember { mutableStateOf(Api.configured()) }
    if (!configured) SetupScreen(onDone = { configured = true })
    else Connected(onReset = { configured = false })
}

/** Se connecte au serveur (maison, puis extérieur) avant d'afficher les onglets. */
@Composable
fun Connected(onReset: () -> Unit) {
    var state by remember { mutableStateOf<Load<Unit>>(Load.Busy) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        state = Load.Busy
        state = try {
            Data.connect(); Load.Ok(Unit)
        } catch (e: Exception) {
            Load.Err(errText(e))
        }
    }
    when (val s = state) {
        is Load.Busy -> Busy()
        is Load.Err -> Column(Modifier.fillMaxSize().background(Bg)) {
            Box(Modifier.weight(1f)) {
                ErrorBox(tr("Impossible de joindre le serveur Luciole : {e}.\n\nÀ l'extérieur de la maison, activez d'abord votre VPN.", "e" to s.message)) { attempt++ }
            }
            Button(onClick = onReset, modifier = Modifier.align(Alignment.CenterHorizontally).padding(bottom = 40.dp)) {
                Text(tr("Changer de serveur"))
            }
        }
        is Load.Ok -> MainTabs(onReset)
    }
}

private data class Tab(val route: String, val label: String, val icon: ImageVector)

private val tabs = listOf(
    Tab("home", "Accueil", Icons.Filled.Home),
    Tab("live", "Direct", Icons.Filled.PlayArrow),
    Tab("films", "Films", Icons.Filled.Star),
    Tab("series", "Séries", Icons.Filled.List),
    Tab("library", "Bibliothèque", Icons.Filled.Favorite),
)

@Composable
fun MainTabs(onReset: () -> Unit) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route ?: "home"
    Scaffold(
        containerColor = Bg,
        bottomBar = {
            NavigationBar(containerColor = Panel) {
                tabs.forEach { t ->
                    NavigationBarItem(
                        selected = route == t.route,
                        onClick = {
                            nav.navigate(t.route) {
                                popUpTo("home") { saveState = true }
                                launchSingleTop = true
                                restoreState = true
                            }
                            // chaque onglet retrouve la fiche où on l'a laissé, mais pas les Réglages ni la
                            // Recherche, ouverts depuis l'en-tête par-dessus lui
                            while ((nav.currentDestination?.route ?: "") in setOf("settings", "search") &&
                                nav.previousBackStackEntry != null) {
                                if (!nav.popBackStack()) break
                            }
                        },
                        icon = { Icon(t.icon, contentDescription = tr(t.label)) },
                        label = { Text(tr(t.label), fontSize = 11.sp, maxLines = 1) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = OnAccent, indicatorColor = Accent,
                            selectedTextColor = Accent, unselectedIconColor = Soft, unselectedTextColor = Muted
                        )
                    )
                }
            }
        }
    ) { pad ->
        NavHost(nav, startDestination = "home", modifier = Modifier.padding(pad)) {
            composable("home") { HomeScreen(nav) }
            composable("live") { LiveScreen() }
            composable("films") { VodScreen("vod", nav) }
            composable("series") { VodScreen("series", nav) }
            composable("library") { LibraryScreen(nav) }
            composable("search") { SearchScreen(nav) }
            composable("settings") { SettingsScreen(onReset) }
            composable("movie/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) {
                MovieScreen(it.arguments?.getLong("id") ?: 0L, nav)
            }
            composable("show/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) {
                ShowScreen(it.arguments?.getLong("id") ?: 0L, nav)
            }
        }
    }
}

/** Ouvre la fiche d'un film ou d'une série. */
fun NavHostController.openItem(kind: String, id: Long) {
    navigate(if (kind == "series") "show/$id" else "movie/$id")
}

/** En-tête des onglets : le point lumineux de Luciole, un titre, et l'accès aux réglages. */
@Composable
fun Header(title: String, nav: NavHostController?) {
    Row(
        Modifier
            .fillMaxWidth()
            .statusBarsPadding()
            .padding(start = 16.dp, end = 8.dp, top = 10.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            Modifier
                .size(12.dp)
                .clip(CircleShape)
                .background(Accent)
        )
        Text(
            title, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = TextMain,
            modifier = Modifier
                .padding(start = 12.dp)
                .weight(1f)
        )
        if (nav != null) {
            // la recherche, depuis tous les onglets (la barre du bas garde la place pour la Bibliothèque)
            androidx.compose.material3.IconButton(onClick = { nav.navigate("search") { launchSingleTop = true } }) {
                Icon(Icons.Filled.Search, contentDescription = tr("Recherche"), tint = Soft)
            }
            androidx.compose.material3.IconButton(onClick = { nav.navigate("settings") { launchSingleTop = true } }) {
                Icon(Icons.Filled.Settings, contentDescription = tr("Réglages"), tint = Soft)
            }
        }
    }
}

/** Adresse du serveur à la maison et, pour l'extérieur, celle qu'on atteint par le VPN. */
@Composable
fun SetupScreen(onDone: () -> Unit) {
    var home by remember { mutableStateOf(Api.home) }
    var away by remember { mutableStateOf(Api.away) }
    var token by remember { mutableStateOf(Api.token) }
    var msg by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    Column(
        Modifier
            .fillMaxSize()
            .background(Bg)
            .statusBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .size(16.dp)
                    .clip(CircleShape)
                    .background(Accent)
            )
            Text("Luciole", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = TextMain, modifier = Modifier.padding(start = 12.dp))
        }
        Text(tr("Votre serveur Luciole"), fontSize = 20.sp, fontWeight = FontWeight.Bold, color = TextMain)
        Text(
            tr("L'adresse est celle de la page web de Luciole (par exemple 192.168.1.20:8765)."),
            color = Soft, fontSize = 14.sp
        )
        OutlinedTextField(
            value = home, onValueChange = { home = it }, singleLine = true,
            label = { Text(tr("À la maison")) }, placeholder = { Text("192.168.1.20:8765") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth()
        )
        OutlinedTextField(
            value = away, onValueChange = { away = it }, singleLine = true,
            label = { Text(tr("À l'extérieur (facultatif)")) }, placeholder = { Text(tr("adresse par le VPN")) },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth()
        )
        Text(
            tr("Hors de la maison, Luciole essaie cette adresse : celle du serveur à travers votre VPN (WireGuard de la box, Tailscale…)."),
            color = Muted, fontSize = 13.sp
        )
        OutlinedTextField(
            value = token, onValueChange = { token = it }, singleLine = true,
            label = { Text(tr("Mot de passe du serveur (s'il en a un)")) },
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth()
        )
        if (msg.isNotEmpty()) Text(msg, color = if (msg.startsWith("✓")) Accent else Danger, fontSize = 14.sp)
        Spacer(Modifier.height(4.dp))
        Button(
            enabled = !busy && (home.isNotBlank() || away.isNotBlank()),
            modifier = Modifier.fillMaxWidth().height(52.dp),
            onClick = {
                busy = true
                msg = tr("Connexion…")
                scope.launch {
                    val tries = listOf(home, away).filter { it.isNotBlank() }
                    var ok = false
                    var err = ""
                    for (a in tries) {
                        try {
                            val st = Data.io { Api.test(a, token) }
                            msg = tr("✓ Connecté (Luciole {v})", "v" to st.optString("version"))
                            ok = true
                            break
                        } catch (e: Exception) {
                            err = errText(e)
                        }
                    }
                    busy = false
                    if (ok) {
                        Api.save(home, away, token)
                        onDone()
                    } else msg = tr("Connexion impossible : {e}", "e" to err)
                }
            }
        ) { Text(tr("Se connecter"), fontSize = 16.sp) }
    }
}
