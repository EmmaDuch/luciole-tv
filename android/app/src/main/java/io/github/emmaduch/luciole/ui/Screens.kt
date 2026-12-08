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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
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
import androidx.navigation.NavHostController
import io.github.emmaduch.luciole.Category
import io.github.emmaduch.luciole.Channel
import io.github.emmaduch.luciole.Data
import io.github.emmaduch.luciole.Home
import io.github.emmaduch.luciole.Item
import io.github.emmaduch.luciole.PlayerActivity

/* ================= Accueil ================= */

@Composable
fun HomeScreen(nav: NavHostController) {
    val ctx = LocalContext.current
    var state by remember { mutableStateOf<Load<Home>>(Load.Busy) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        state = try {
            Load.Ok(Data.home())
        } catch (e: Exception) {
            Load.Err(errText(e))
        }
    }
    Column(Modifier.fillMaxSize().background(Bg)) {
        Header("Luciole", nav)
        when (val s = state) {
            is Load.Busy -> Busy()
            is Load.Err -> ErrorBox(s.message) { attempt++ }
            is Load.Ok -> {
                val h = s.value
                LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
                    h.hero.firstOrNull()?.let { top ->
                        item { HeroCard(top) { nav.openItem(top.kind, top.id) } }
                    }
                    if (h.cont.isNotEmpty()) {
                        item { SectionTitle("Continuer") }
                        item { ContinueRow(h.cont, nav) }
                    }
                    val chans = (h.recentChannels + h.channels).distinctBy { it.id }
                    if (chans.isNotEmpty()) {
                        item { SectionTitle("Vos chaînes") }
                        items(chans.take(8), key = { "c" + it.id }) { c -> ChannelRow(c) { PlayerActivity.live(ctx, "all", c) } }
                    }
                    if (h.movies.isNotEmpty()) {
                        item { SectionTitle("Nouveaux films") }
                        item { PosterRow(h.movies) { nav.openItem(it.kind, it.id) } }
                    }
                    if (h.series.isNotEmpty()) {
                        item { SectionTitle("Nouvelles séries") }
                        item { PosterRow(h.series) { nav.openItem(it.kind, it.id) } }
                    }
                }
            }
        }
    }
}

@Composable
fun HeroCard(it: Item, onClick: () -> Unit) {
    Box(
        Modifier
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .fillMaxWidth()
            .aspectRatio(16f / 9f)
            .clip(RoundedCornerShape(16.dp))
            .clickable(onClick = onClick)
    ) {
        Img(it.backdrop ?: it.poster, Modifier.fillMaxSize())
        Box(
            Modifier
                .fillMaxSize()
                .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xDD000000))))
        )
        Column(
            Modifier
                .align(Alignment.BottomStart)
                .padding(16.dp)
        ) {
            Text("À L'AFFICHE", color = Accent, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            Text(it.name, color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

/** « Continuer » : grande image, progression, et la reprise d'une série. */
@Composable
fun ContinueRow(list: List<Item>, nav: NavHostController) {
    LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        items(list, key = { "k" + it.kind + it.id }) { it ->
            Column(
                Modifier
                    .width(220.dp)
                    .clickable { nav.openItem(it.kind, it.id) }
            ) {
                Box {
                    Img(
                        it.backdrop ?: it.poster, Modifier
                            .fillMaxWidth()
                            .aspectRatio(16f / 9f)
                            .clip(RoundedCornerShape(10.dp))
                    )
                    it.progress?.let { p ->
                        ProgressLine(p.pct / 100f, Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(8.dp))
                    }
                }
                Text(it.name, color = TextMain, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 6.dp))
                val sub = listOfNotNull(
                    it.resumeLabel.ifEmpty { null },
                    it.progress?.let { p -> if (p.remaining > 0) "${p.remaining} min restantes" else null }
                ).joinToString(" · ")
                if (sub.isNotEmpty()) Text(sub, color = Muted, fontSize = 12.sp)
            }
        }
    }
}

/* ================= Direct ================= */

@Composable
fun LiveScreen() {
    val ctx = LocalContext.current
    var cats by remember { mutableStateOf<List<Category>>(emptyList()) }
    var cat by rememberSaveable { mutableStateOf("all") }
    var state by remember { mutableStateOf<Load<List<Channel>>>(Load.Busy) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        cats = try {
            Data.categories("live")
        } catch (e: Exception) {
            emptyList()
        }
    }
    LaunchedEffect(cat, attempt) {
        state = Load.Busy
        state = try {
            Load.Ok(Data.live(cat))
        } catch (e: Exception) {
            Load.Err(errText(e))
        }
    }
    Column(Modifier.fillMaxSize().background(Bg)) {
        Header("TV en direct", null)
        CategoryPills(cats, cat, "Toutes") { cat = it }
        when (val s = state) {
            is Load.Busy -> Busy()
            is Load.Err -> ErrorBox(s.message) { attempt++ }
            is Load.Ok -> if (s.value.isEmpty()) ErrorBox("Aucune chaîne dans cette catégorie.") else
                LazyColumn(Modifier.fillMaxSize()) {
                    items(s.value, key = { it.id }) { c ->
                        ChannelRow(c) { PlayerActivity.live(ctx, cat, c) }
                        HorizontalDivider(color = Line.copy(alpha = 0.4f), modifier = Modifier.padding(start = 92.dp))
                    }
                }
        }
    }
}

/* ================= Films et séries ================= */

@Composable
fun VodScreen(kind: String, nav: NavHostController) {
    var cats by remember { mutableStateOf<List<Category>>(emptyList()) }
    var cat by rememberSaveable(kind) { mutableStateOf("all") }
    val list = remember(kind, cat) { mutableStateListOf<Item>() }
    var total by remember(kind, cat) { mutableIntStateOf(-1) }
    var loading by remember(kind, cat) { mutableStateOf(false) }
    var error by remember(kind, cat) { mutableStateOf("") }
    val grid = rememberLazyGridState()

    LaunchedEffect(kind) {
        cats = try {
            Data.categories(kind)
        } catch (e: Exception) {
            emptyList()
        }
    }
    // une page de plus quand on approche du bas
    val wantMore by remember(kind, cat) {
        derivedStateOf {
            val last = grid.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0
            total < 0 || (list.size < total && last >= list.size - 12)
        }
    }
    LaunchedEffect(kind, cat, wantMore) {
        if (!wantMore || loading) return@LaunchedEffect
        loading = true
        try {
            val (page, n) = Data.page(kind, cat, list.size)
            list.addAll(page.filter { p -> list.none { it.id == p.id } })
            total = if (page.isEmpty()) list.size else n
            error = ""
        } catch (e: Exception) {
            error = errText(e)
            if (total < 0) total = 0
        }
        loading = false
    }
    Column(Modifier.fillMaxSize().background(Bg)) {
        Header(if (kind == "vod") "Films" else "Séries", nav)
        CategoryPills(cats, cat, if (kind == "vod") "Tous les films" else "Toutes les séries") { cat = it }
        if (error.isNotEmpty() && list.isEmpty()) {
            ErrorBox(error) { error = ""; total = -1 }
        } else if (total == 0 && list.isEmpty()) {
            ErrorBox("Rien dans cette catégorie.")
        } else {
            LazyVerticalGrid(
                columns = GridCells.Adaptive(104.dp), state = grid,
                contentPadding = PaddingValues(16.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
                modifier = Modifier.fillMaxSize()
            ) {
                items(list.size, key = { list[it].kind + list[it].id }) { i ->
                    val it = list[i]
                    PosterCard(it, width = null) { nav.openItem(it.kind, it.id) }
                }
                if (loading) item(span = { GridItemSpan(maxLineSpan) }) { Busy(Modifier.fillMaxWidth().height(80.dp)) }
            }
        }
    }
}

@Composable
fun Spacer16() = Spacer(Modifier.height(16.dp))

@Composable
fun MetaLine(parts: List<String>) {
    val t = parts.filter { it.isNotBlank() }.joinToString("  ·  ")
    if (t.isNotEmpty()) Text(t, color = Soft, fontSize = 13.sp)
}

@Composable
fun RowGap(content: @Composable () -> Unit) = Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) { content() }
