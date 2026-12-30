package io.github.emmaduch.luciole.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import io.github.emmaduch.luciole.Api
import io.github.emmaduch.luciole.BuildConfig
import io.github.emmaduch.luciole.Channel
import io.github.emmaduch.luciole.Data
import io.github.emmaduch.luciole.PlayerActivity
import io.github.emmaduch.luciole.Prog
import io.github.emmaduch.luciole.SearchResult
import io.github.emmaduch.luciole.LOCALE
import io.github.emmaduch.luciole.tr
import kotlinx.coroutines.delay

/* ================= Recherche : chaînes, programmes, films, séries ================= */

@Composable
fun SearchScreen(nav: NavHostController) {
    val ctx = LocalContext.current
    var q by rememberSaveable { mutableStateOf("") }
    var state by remember { mutableStateOf<Load<SearchResult>?>(null) }
    LaunchedEffect(q) {
        val t = q.trim()
        if (t.length < 2) {
            state = null; return@LaunchedEffect
        }
        delay(350)
        state = Load.Busy
        state = try {
            Load.Ok(Data.search(t))
        } catch (e: Exception) {
            Load.Err(errText(e))
        }
    }
    Column(Modifier.fillMaxSize().background(Bg)) {
        Header(tr("Recherche"), nav)
        OutlinedTextField(
            value = q, onValueChange = { q = it }, singleLine = true,
            placeholder = { Text(tr("Chaîne, programme, film, série…")) },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 6.dp)
        )
        when (val s = state) {
            null -> ErrorBox(tr("Tapez au moins deux lettres."))
            is Load.Busy -> Busy()
            is Load.Err -> ErrorBox(s.message)
            is Load.Ok -> {
                val r = s.value
                if (r.live.isEmpty() && r.progs.isEmpty() && r.vod.isEmpty() && r.series.isEmpty()) {
                    ErrorBox(tr("Rien trouvé pour « {q} ».", "q" to q.trim()))
                } else LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
                    if (r.live.isNotEmpty()) {
                        item { SectionTitle(tr("TV en direct ({n})", "n" to r.live.size)) }
                        items(r.live, key = { "l" + it.id }) { c -> ChannelRow(c) { PlayerActivity.live(ctx, "all", c) } }
                    }
                    if (r.progs.isNotEmpty()) {
                        item { SectionTitle(tr("Programmes TV ({n})", "n" to r.progs.size)) }
                        items(r.progs.size, key = { "p" + r.progs[it].second.id + "-" + r.progs[it].first.start }) { i ->
                            val (p, c) = r.progs[i]
                            ProgRow(p, c) {
                                val now = nowSec()
                                when {
                                    p.start <= now && p.stop > now -> PlayerActivity.live(ctx, "all", c)
                                    p.stop <= now && c.archive -> PlayerActivity.replay(ctx, c, p)
                                    else -> android.widget.Toast.makeText(
                                        ctx, tr("Commence à {t} sur {c}", "t" to hm(p.start), "c" to c.name), android.widget.Toast.LENGTH_SHORT
                                    ).show()
                                }
                            }
                        }
                    }
                    if (r.vod.isNotEmpty()) {
                        item { SectionTitle(tr("Films ({n})", "n" to r.vod.size)) }
                        item { PosterRow(r.vod) { nav.openItem(it.kind, it.id) } }
                    }
                    if (r.series.isNotEmpty()) {
                        item { SectionTitle(tr("Séries ({n})", "n" to r.series.size)) }
                        item { PosterRow(r.series) { nav.openItem(it.kind, it.id) } }
                    }
                }
            }
        }
    }
}

private fun dayLabel(t: Long): String {
    val cal = java.util.Calendar.getInstance()
    cal.set(java.util.Calendar.HOUR_OF_DAY, 0); cal.set(java.util.Calendar.MINUTE, 0)
    cal.set(java.util.Calendar.SECOND, 0); cal.set(java.util.Calendar.MILLISECOND, 0)
    val d0 = cal.timeInMillis / 1000
    val days = Math.floorDiv(t - d0, 86400L)
    return when (days) {
        0L -> tr("Aujourd'hui")
        1L -> tr("Demain")
        -1L -> tr("Hier")
        else -> java.text.SimpleDateFormat("EEE d MMM", LOCALE).format(java.util.Date(t * 1000))
    }
}

@Composable
private fun ProgRow(p: Prog, c: Channel, onClick: () -> Unit) {
    val now = nowSec()
    val state = when {
        p.start <= now && p.stop > now -> tr("EN COURS · ")
        p.stop <= now -> tr("REPLAY · ")
        else -> ""
    }
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Img(
            p.image ?: c.logo, Modifier
                .size(width = 112.dp, height = 63.dp)
                .clip(RoundedCornerShape(8.dp)), crop = p.image != null
        )
        Column(
            Modifier
                .weight(1f)
                .padding(start = 12.dp)
        ) {
            Text(p.title, color = TextMain, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(
                state + dayLabel(p.start) + " · " + hm(p.start) + " – " + hm(p.stop),
                color = if (p.start <= now && p.stop > now) Accent else Soft, fontSize = 12.5.sp, maxLines = 1
            )
            Text(c.name, color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/* ================= Réglages ================= */

@Composable
fun SettingsScreen(onReset: () -> Unit) {
    Column(Modifier.fillMaxSize().background(Bg)) {
        Header(tr("Réglages"), null)
        Column(Modifier.padding(16.dp)) {
            Text(tr("Serveur"), color = Muted, fontSize = 13.sp, fontWeight = FontWeight.Bold)
            Text(
                tr(if (Api.isHome()) "Connecté à {a} (maison)" else "Connecté à {a} (extérieur)", "a" to Api.base),
                color = TextMain, fontSize = 15.sp, modifier = Modifier.padding(top = 6.dp)
            )
            Text(tr("Maison : {a}", "a" to Api.home.ifEmpty { "—" }), color = Soft, fontSize = 14.sp, modifier = Modifier.padding(top = 10.dp))
            Text(tr("Extérieur : {a}", "a" to Api.away.ifEmpty { "—" }), color = Soft, fontSize = 14.sp)
            OutlinedButton(onClick = onReset, modifier = Modifier.padding(top = 18.dp).fillMaxWidth()) {
                Text(tr("Changer de serveur"), color = TextMain)
            }
            Text(
                tr("Luciole pour Android {v}", "v" to BuildConfig.VERSION_NAME),
                color = Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 30.dp)
            )
        }
    }
}
