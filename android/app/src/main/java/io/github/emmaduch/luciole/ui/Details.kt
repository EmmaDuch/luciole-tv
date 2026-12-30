package io.github.emmaduch.luciole.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import androidx.navigation.NavHostController
import io.github.emmaduch.luciole.Data
import io.github.emmaduch.luciole.Episode
import io.github.emmaduch.luciole.MovieDetail
import io.github.emmaduch.luciole.PlayerActivity
import io.github.emmaduch.luciole.SeriesDetail
import io.github.emmaduch.luciole.dur
import io.github.emmaduch.luciole.tr
import kotlinx.coroutines.launch

/** Recharge à chaque retour sur l'écran (après la lecture : la reprise a changé). */
@Composable
fun <T> rememberOnResume(key: Any, load: suspend () -> T): Pair<Load<T>, () -> Unit> {
    var state by remember(key) { mutableStateOf<Load<T>>(Load.Busy) }
    var attempt by remember(key) { mutableIntStateOf(0) }
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(key, attempt) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            state = try {
                Load.Ok(load())
            } catch (e: Exception) {
                if (state is Load.Ok) state else Load.Err(errText(e))
            }
        }
    }
    val retry: () -> Unit = { attempt++ }
    return Pair(state, retry)
}

@Composable
private fun Backdrop(path: String?, nav: NavHostController) {
    Box(
        Modifier
            .fillMaxWidth()
            .aspectRatio(16f / 10f)
    ) {
        Img(path, Modifier.fillMaxSize())
        Box(
            Modifier
                .fillMaxSize()
                .background(Brush.verticalGradient(listOf(Color(0x66000000), Color.Transparent, Bg)))
        )
        IconButton(
            onClick = { nav.popBackStack() },
            modifier = Modifier
                .statusBarsPadding()
                .padding(6.dp)
        ) { Icon(Icons.Filled.ArrowBack, contentDescription = tr("Retour"), tint = Color.White) }
    }
}


/* ================= Film ================= */

@Composable
fun MovieScreen(id: Long, nav: NavHostController) {
    val ctx = LocalContext.current
    val (state, retry) = rememberOnResume(id) { Data.movie(id) }
    when (state) {
        is Load.Busy -> Busy(Modifier.fillMaxSize().background(Bg))
        is Load.Err -> Column(Modifier.fillMaxSize().background(Bg)) { Header(tr("Film"), null); ErrorBox(state.message, retry) }
        is Load.Ok -> {
            val m: MovieDetail = state.value
            LazyColumn(Modifier.fillMaxSize().background(Bg), contentPadding = PaddingValues(bottom = 32.dp)) {
                item { Backdrop(m.backdrop ?: m.poster, nav) }
                item {
                    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(m.name, fontSize = 26.sp, fontWeight = FontWeight.Bold, color = TextMain)
                        MetaLine(
                            listOf(
                                m.year, m.genre, dur(m.duration),
                                if (m.rating > 0) "★ %.1f".format(m.rating) else ""
                            )
                        )
                        val p = m.progress
                        Button(
                            onClick = { PlayerActivity.movie(ctx, m.id, m.name) },
                            modifier = Modifier.fillMaxWidth().height(50.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = OnAccent)
                        ) {
                            Icon(Icons.Filled.PlayArrow, contentDescription = null)
                            Text(
                                if (p != null && p.pct in 1..94 && p.remaining > 0) tr("Reprendre ({d} restantes)", "d" to dur(p.remaining)) else tr("Regarder"),
                                fontWeight = FontWeight.Bold, modifier = Modifier.padding(start = 6.dp)
                            )
                        }
                        if (p != null && p.pct in 1..94) {
                            ProgressLine(p.pct / 100f, Modifier.fillMaxWidth())
                            OutlinedButton(
                                onClick = { PlayerActivity.movie(ctx, m.id, m.name, fromStart = true) },
                                modifier = Modifier.fillMaxWidth()
                            ) { Text(tr("Depuis le début"), color = TextMain) }
                        }
                        LibraryButton("movie", m.id, m.name, m.library)
                        if (m.plot.isNotEmpty()) Text(m.plot, color = Soft, fontSize = 15.sp, lineHeight = 22.sp)
                        if (m.director.isNotEmpty()) Text(tr("Réalisation : {n}", "n" to m.director), color = Muted, fontSize = 13.sp)
                        if (m.cast.isNotEmpty()) Text(tr("Avec {n}", "n" to m.cast), color = Muted, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}

/* ================= Série ================= */

@Composable
fun ShowScreen(id: Long, nav: NavHostController) {
    val ctx = LocalContext.current
    val (state, retry) = rememberOnResume(id) { Data.series(id) }
    var season by remember(id) { mutableIntStateOf(-1) }
    when (state) {
        is Load.Busy -> Busy(Modifier.fillMaxSize().background(Bg))
        is Load.Err -> Column(Modifier.fillMaxSize().background(Bg)) { Header(tr("Série"), null); ErrorBox(state.message, retry) }
        is Load.Ok -> {
            val s: SeriesDetail = state.value
            // la saison choisie ; au départ, celle de la reprise, sinon la première
            val cur = if (season >= 0) season else
                s.seasons.firstOrNull { se -> se.episodes.any { it.id == s.resumeEpisode } }?.season
                    ?: s.seasons.firstOrNull()?.season ?: 0
            val eps: List<Episode> = s.seasons.firstOrNull { it.season == cur }?.episodes ?: emptyList()
            fun playFrom(list: List<Episode>, i: Int, fromStart: Boolean = false) =
                PlayerActivity.episodes(ctx, s.id, s.name, list, i, fromStart)

            LazyColumn(Modifier.fillMaxSize().background(Bg), contentPadding = PaddingValues(bottom = 32.dp)) {
                item { Backdrop(s.backdrop ?: s.poster, nav) }
                item {
                    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(s.name, fontSize = 26.sp, fontWeight = FontWeight.Bold, color = TextMain)
                        MetaLine(listOf(s.genre, if (s.rating > 0) "★ %.1f".format(s.rating) else "", tr("{n} saison(s)", "n" to s.seasons.size)))
                        Button(
                            onClick = {
                                // reprise : l'épisode commencé (ou le suivant), sinon le tout premier
                                val all = s.seasons.flatMap { it.episodes }
                                val i = all.indexOfFirst { it.id == s.resumeEpisode }
                                if (all.isNotEmpty()) playFrom(all, if (i >= 0) i else 0)
                            },
                            modifier = Modifier.fillMaxWidth().height(50.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = OnAccent)
                        ) {
                            Icon(Icons.Filled.PlayArrow, contentDescription = null)
                            Text(
                                if (s.resumeEpisode != 0L) tr("Reprendre {e}", "e" to s.resumeLabel) else tr("Regarder"),
                                fontWeight = FontWeight.Bold, modifier = Modifier.padding(start = 6.dp)
                            )
                        }
                        LibraryButton("series", s.id, s.name, s.library)
                        if (s.plot.isNotEmpty()) Text(s.plot, color = Soft, fontSize = 15.sp, lineHeight = 22.sp)
                    }
                }
                if (s.seasons.size > 1) item {
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 14.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(s.seasons, key = { it.season }) { se ->
                            Pill(if (se.season == 0) tr("Bonus") else tr("Saison {n}", "n" to se.season), se.season == cur) { season = se.season }
                        }
                    }
                } else item { Spacer(Modifier.height(14.dp)) }
                items(eps.size, key = { eps[it].id }) { i ->
                    EpisodeRow(eps[i]) { playFrom(eps, i) }
                }
            }
        }
    }
}

/** Ranger le titre dans la Bibliothèque, ou l'en retirer. */
@Composable
private fun LibraryButton(kind: String, id: Long, name: String, initial: String?) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var cat by remember(kind, id, initial) { mutableStateOf(initial) }
    var busy by remember { mutableStateOf(false) }
    fun toast(t: String) = android.widget.Toast.makeText(ctx, t, android.widget.Toast.LENGTH_SHORT).show()
    OutlinedButton(
        enabled = !busy,
        onClick = {
            busy = true
            scope.launch {
                try {
                    if (cat == null) {
                        val c = Data.libraryAdd(kind, id)
                        cat = c.ifEmpty { tr("Bibliothèque") }
                        toast(tr("Ajouté à « {c} »", "c" to cat))
                    } else {
                        Data.libraryRemove(kind, id)
                        cat = null
                        toast(tr("« {n} » retiré de la Bibliothèque", "n" to name))
                    }
                } catch (e: Exception) {
                    toast(errText(e))
                }
                busy = false
            }
        },
        modifier = Modifier.fillMaxWidth()
    ) {
        Icon(
            if (cat == null) Icons.Filled.FavoriteBorder else Icons.Filled.Favorite, contentDescription = null,
            tint = if (cat == null) TextMain else Accent, modifier = Modifier.size(18.dp)
        )
        Column(Modifier.padding(start = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                if (cat == null) tr("Ajouter à la Bibliothèque") else tr("Dans la Bibliothèque · {c}", "c" to cat),
                color = TextMain, maxLines = 1, overflow = TextOverflow.Ellipsis
            )
            if (cat != null) Text(tr("Retirer de la Bibliothèque"), color = Muted, fontSize = 11.sp)
        }
    }
}

@Composable
private fun EpisodeRow(e: Episode, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp)
    ) {
        Box(Modifier.width(140.dp)) {
            Img(
                e.thumb, Modifier
                    .fillMaxWidth()
                    .aspectRatio(16f / 9f)
                    .clip(RoundedCornerShape(8.dp))
            )
            e.progress?.let { p -> ProgressLine(p.pct / 100f, Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(6.dp)) }
        }
        Column(
            Modifier
                .weight(1f)
                .padding(start = 12.dp)
        ) {
            Text("${e.episode}. ${e.title}", color = TextMain, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (e.duration > 0) Text(dur(e.duration), color = Muted, fontSize = 12.sp)
            if (e.plot.isNotEmpty()) Text(e.plot, color = Soft, fontSize = 12.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
        }
    }
}
