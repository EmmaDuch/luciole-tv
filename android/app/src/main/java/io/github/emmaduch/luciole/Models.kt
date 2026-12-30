package io.github.emmaduch.luciole

import org.json.JSONArray
import org.json.JSONObject

/* Ce que renvoie le serveur, réduit à ce que l'application affiche. */

data class Prog(val start: Long, val stop: Long, val title: String, val desc: String, val image: String?)

data class Channel(
    val id: Long, val num: Int, val name: String, val logo: String?,
    val now: Prog?, val next: Prog?, val archive: Boolean, val fav: Boolean
)

data class Category(val id: String, val name: String, val count: Int, val own: Boolean)

data class Progress(val position: Double, val duration: Double, val pct: Int, val remaining: Int)

data class Item(
    val kind: String, val id: Long, val name: String, val poster: String?, val backdrop: String?,
    val rating: Double, val progress: Progress?,
    /** reprise d'une série (accueil « Continuer ») */
    val resumeEpisode: Long = 0, val resumeLabel: String = ""
)

data class Episode(
    val id: Long, val season: Int, val episode: Int, val title: String, val plot: String,
    val duration: Int, val thumb: String?, val progress: Progress?
)

data class Season(val season: Int, val episodes: List<Episode>)

data class MovieDetail(
    val id: Long, val name: String, val plot: String, val genre: String, val year: String,
    val duration: Int, val rating: Double, val poster: String?, val backdrop: String?,
    val cast: String, val director: String, val progress: Progress?,
    /** catégorie de la Bibliothèque où le film est rangé, ou null */
    val library: String? = null
)

data class SeriesDetail(
    val id: Long, val name: String, val plot: String, val genre: String, val rating: Double,
    val poster: String?, val backdrop: String?, val seasons: List<Season>,
    val resumeEpisode: Long, val resumeLabel: String,
    val library: String? = null
)

/** Bibliothèque : la sélection de l'utilisateur, rangée dans ses catégories. */
data class LibCat(val id: Int, val name: String, val count: Int)

data class LibraryPage(val cats: List<LibCat>, val items: List<Item>, val total: Int)

data class PlayInfo(val url: String, val start: Double, val beat: String)

data class Home(
    val cont: List<Item>, val channels: List<Channel>, val recentChannels: List<Channel>,
    val hero: List<Item>, val movies: List<Item>, val series: List<Item>
)

data class SearchResult(val live: List<Channel>, val progs: List<Pair<Prog, Channel>>, val vod: List<Item>, val series: List<Item>)

/* ---------- lecture du JSON ---------- */

private fun JSONObject.str(k: String): String = if (isNull(k)) "" else optString(k, "")
private fun JSONObject.strOrNull(k: String): String? = str(k).ifEmpty { null }

private inline fun <T> JSONArray?.map(f: (JSONObject) -> T): List<T> {
    if (this == null) return emptyList()
    val out = ArrayList<T>(length())
    for (i in 0 until length()) optJSONObject(i)?.let { out.add(f(it)) }
    return out
}

fun prog(o: JSONObject?): Prog? = o?.let {
    Prog(it.optLong("start"), it.optLong("stop"), it.str("title"), it.str("desc"), it.strOrNull("image"))
}

fun progress(o: JSONObject?): Progress? = o?.let {
    Progress(it.optDouble("position", 0.0), it.optDouble("duration", 0.0), it.optInt("pct"), it.optInt("remaining"))
}

fun channel(o: JSONObject) = Channel(
    o.optLong("id"), o.optInt("num"), o.str("name"), o.strOrNull("logo"),
    prog(o.optJSONObject("now")), prog(o.optJSONObject("next")), o.optBoolean("archive"), o.optBoolean("fav")
)

fun parseChannels(a: JSONArray?): List<Channel> = a.map { channel(it) }

fun category(o: JSONObject) = Category(o.str("id"), o.str("name"), o.optInt("count"), o.optBoolean("own"))

fun item(o: JSONObject): Item {
    val r = o.optJSONObject("resume")
    return Item(
        o.str("kind"), o.optLong("id"), o.str("name"), o.strOrNull("poster"), o.strOrNull("backdrop"),
        o.optDouble("rating", 0.0), progress(o.optJSONObject("progress")) ?: progress(r?.optJSONObject("progress")),
        r?.optLong("episode_id") ?: 0L,
        if (r != null) tr("S{s} · É{e}", "s" to r.optInt("season"), "e" to r.optInt("episode")) else ""
    )
}

fun parseItems(a: JSONArray?): List<Item> = a.map { item(it) }

fun parseMovie(o: JSONObject) = MovieDetail(
    o.optLong("id"), o.str("name"), o.str("plot"), o.str("genre"), o.str("year"),
    o.optInt("duration"), o.optDouble("rating", 0.0), o.strOrNull("poster"), o.strOrNull("backdrop"),
    o.str("cast"), o.str("director"), progress(o.optJSONObject("progress")),
    o.optJSONObject("library")?.str("name")
)

fun parseSeries(o: JSONObject): SeriesDetail {
    val seasons = o.optJSONArray("seasons").map { s ->
        val n = s.optInt("season")
        Season(n, s.optJSONArray("episodes").map { e ->
            Episode(
                e.optLong("id"), n, e.optInt("episode"), e.str("title"), e.str("plot"),
                e.optInt("duration"), e.strOrNull("thumb"), progress(e.optJSONObject("progress"))
            )
        })
    }
    val r = o.optJSONObject("resume")
    return SeriesDetail(
        o.optLong("id"), o.str("name"), o.str("plot"), o.str("genre"), o.optDouble("rating", 0.0),
        o.strOrNull("poster"), o.strOrNull("backdrop"), seasons,
        r?.optLong("episode_id") ?: 0L,
        if (r != null) tr("S{s} · É{e}", "s" to r.optInt("season"), "e" to r.optInt("episode")) else "",
        o.optJSONObject("library")?.str("name")
    )
}

fun parseLibrary(o: JSONObject) = LibraryPage(
    o.optJSONArray("cats").map { LibCat(it.optInt("id"), it.str("name"), it.optInt("count")) }.filter { it.count > 0 },
    parseItems(o.optJSONArray("items")), o.optInt("total")
)

fun parseHome(o: JSONObject) = Home(
    parseItems(o.optJSONArray("continue")), parseChannels(o.optJSONArray("channels")), parseChannels(o.optJSONArray("recent_channels")),
    parseItems(o.optJSONArray("hero")), parseItems(o.optJSONArray("recent_movies")), parseItems(o.optJSONArray("recent_series"))
)

fun parseSearch(o: JSONObject) = SearchResult(
    parseChannels(o.optJSONArray("live")),
    o.optJSONArray("progs").map { p -> Pair(prog(p)!!, channel(p.optJSONObject("channel") ?: JSONObject())) },
    parseItems(o.optJSONArray("vod")), parseItems(o.optJSONArray("series"))
)

fun parsePlay(o: JSONObject) = PlayInfo(o.str("url"), o.optDouble("start", 0.0), o.str("beat"))
