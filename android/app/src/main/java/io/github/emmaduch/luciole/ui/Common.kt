package io.github.emmaduch.luciole.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import io.github.emmaduch.luciole.Api
import io.github.emmaduch.luciole.Category
import io.github.emmaduch.luciole.Channel
import io.github.emmaduch.luciole.Item
import io.github.emmaduch.luciole.LOCALE
import io.github.emmaduch.luciole.tr
import java.text.SimpleDateFormat
import java.util.Date

/** Résultat d'un chargement : en cours, réussi ou en erreur. */
sealed class Load<out T> {
    data object Busy : Load<Nothing>()
    data class Ok<T>(val value: T) : Load<T>()
    data class Err(val message: String) : Load<Nothing>()
}

fun errText(e: Throwable): String = e.message ?: e.javaClass.simpleName

@Composable
fun Busy(modifier: Modifier = Modifier.fillMaxSize()) {
    Box(modifier, contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Accent) }
}

@Composable
fun ErrorBox(message: String, onRetry: (() -> Unit)? = null) {
    Column(
        Modifier
            .fillMaxSize()
            .padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(message, color = Soft, textAlign = TextAlign.Center)
        if (onRetry != null) {
            Spacer(Modifier.height(16.dp))
            Button(onClick = onRetry) { Text(tr("Réessayer")) }
        }
    }
}

@Composable
fun Img(path: String?, modifier: Modifier, crop: Boolean = true) {
    val u = Api.url(path)
    if (u == null) {
        Box(modifier.background(Card2))
    } else {
        AsyncImage(
            model = u, contentDescription = null, modifier = modifier.background(Card2),
            contentScale = if (crop) ContentScale.Crop else ContentScale.Fit
        )
    }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
    Text(
        text, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = TextMain,
        modifier = modifier.padding(start = 16.dp, end = 16.dp, top = 22.dp, bottom = 10.dp)
    )
}

/** Barre de progression fine (reprise, programme en cours). */
@Composable
fun ProgressLine(pct: Float, modifier: Modifier = Modifier) {
    Box(
        modifier
            .height(3.dp)
            .clip(RoundedCornerShape(2.dp))
            .background(Line)
    ) {
        Box(
            Modifier
                .fillMaxWidth(pct.coerceIn(0f, 1f))
                .height(3.dp)
                .background(Accent)
        )
    }
}

/** Une affiche de film ou de série. */
@Composable
fun PosterCard(it: Item, width: Int? = 112, onClick: () -> Unit) {
    val m = if (width != null) Modifier.width(width.dp) else Modifier.fillMaxWidth()
    Column(m.clickable(onClick = onClick)) {
        Box {
            Img(
                it.poster, Modifier
                    .fillMaxWidth()
                    .aspectRatio(2f / 3f)
                    .clip(RoundedCornerShape(10.dp))
            )
            it.progress?.let { p ->
                ProgressLine(
                    p.pct / 100f, Modifier
                        .align(Alignment.BottomCenter)
                        .fillMaxWidth()
                        .padding(8.dp)
                )
            }
        }
        Text(
            it.name, fontSize = 12.5.sp, color = Soft, maxLines = 2, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(top = 6.dp)
        )
    }
}

@Composable
fun PosterRow(list: List<Item>, onClick: (Item) -> Unit) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        items(list, key = { it.kind + it.id }) { PosterCard(it) { onClick(it) } }
    }
}

/** Une pastille de catégorie. */
@Composable
fun Pill(text: String, on: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(if (on) Accent else Card)
            .border(1.dp, if (on) Accent else Line, RoundedCornerShape(50))
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 8.dp)
    ) {
        Text(
            text, fontSize = 14.sp, color = if (on) OnAccent else TextMain,
            fontWeight = if (on) FontWeight.Bold else FontWeight.Normal, maxLines = 1
        )
    }
}

@Composable
fun CategoryPills(cats: List<Category>, current: String, allLabel: String, onPick: (String) -> Unit) {
    LazyRow(
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        item { Pill(allLabel, current == "all") { onPick("all") } }
        items(cats, key = { it.id }) { c -> Pill(c.name, current == c.id) { onPick(c.id) } }
    }
}

fun hm(t: Long): String = SimpleDateFormat("HH:mm", LOCALE).format(Date(t * 1000))

fun nowSec(): Long = System.currentTimeMillis() / 1000

/** Une ligne de chaîne : logo, nom, programme en cours et sa progression. */
@Composable
fun ChannelRow(c: Channel, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            Modifier
                .size(width = 64.dp, height = 44.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(Card),
            contentAlignment = Alignment.Center
        ) {
            if (c.logo != null) Img(c.logo, Modifier.size(width = 56.dp, height = 36.dp).background(Card), crop = false)
            else Text(c.name.take(2).uppercase(), color = Soft, fontWeight = FontWeight.Bold)
        }
        Column(
            Modifier
                .weight(1f)
                .padding(start = 12.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (c.num > 0) Text("${c.num}  ", color = Muted, fontSize = 13.sp)
                Text(c.name, color = TextMain, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (c.fav) Box(
                    Modifier
                        .padding(start = 6.dp)
                        .size(6.dp)
                        .clip(CircleShape)
                        .background(Accent)
                )
            }
            val p = c.now
            if (p != null) {
                Text(
                    hm(p.start) + "  " + p.title, color = Soft, fontSize = 13.sp, maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                val d = (p.stop - p.start).coerceAtLeast(1)
                ProgressLine(((nowSec() - p.start).toFloat() / d), Modifier.fillMaxWidth().padding(top = 5.dp))
            } else {
                Text(tr("Pas de guide"), color = Muted, fontSize = 13.sp)
            }
        }
    }
}
