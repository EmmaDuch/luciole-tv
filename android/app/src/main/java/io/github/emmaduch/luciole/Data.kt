package io.github.emmaduch.luciole

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** Les appels au serveur, hors du fil de l'interface. */
object Data {
    suspend fun <T> io(block: () -> T): T = withContext(Dispatchers.IO) { block() }

    suspend fun connect(): JSONObject = io { Api.connect() }

    suspend fun home(): Home = io { parseHome(Api.get("/api/home")) }

    suspend fun categories(kind: String): List<Category> = io {
        val a = Api.getArray("/api/categories?kind=$kind")
        val out = ArrayList<Category>()
        for (i in 0 until a.length()) {
            val o = a.optJSONObject(i) ?: continue
            if (o.optBoolean("hidden")) continue
            out.add(category(o))
        }
        out
    }

    suspend fun live(cat: String): List<Channel> = io {
        parseChannels(Api.get("/api/live?cat=" + Api.enc(cat)).optJSONArray("channels"))
    }

    /** Une page de films (kind = "vod") ou de séries (kind = "series"). */
    suspend fun page(kind: String, cat: String, offset: Int, sort: String = "recent"): Pair<List<Item>, Int> = io {
        val path = if (kind == "vod") "/api/vod" else "/api/series"
        val o = Api.get("$path?cat=" + Api.enc(cat) + "&limit=60&offset=$offset&sort=$sort")
        Pair(parseItems(o.optJSONArray("items")), o.optInt("total"))
    }

    suspend fun movie(id: Long): MovieDetail = io { parseMovie(Api.get("/api/movie?id=$id")) }

    suspend fun series(id: Long): SeriesDetail = io { parseSeries(Api.get("/api/series/detail?id=$id")) }

    suspend fun search(q: String): SearchResult = io { parseSearch(Api.get("/api/search?q=" + Api.enc(q))) }

    suspend fun play(kind: String, id: Long): PlayInfo = io {
        parsePlay(Api.get("/api/play?kind=$kind&id=$id"))
    }

    /** Replay d'un programme passé (chaîne avec archive). */
    suspend fun replay(channel: Long, start: Long, stop: Long): PlayInfo = io {
        parsePlay(Api.get("/api/play?kind=replay&id=$channel&start=$start&stop=$stop"))
    }

    fun saveProgress(kind: String, id: Long, seriesId: Long, position: Double, duration: Double) {
        val b = JSONObject().put("kind", kind).put("id", id).put("position", position).put("duration", duration)
        if (kind == "episode") b.put("series_id", seriesId)
        try {
            Api.post("/api/progress", b)
        } catch (e: Exception) { /* la reprise attendra le prochain envoi */ }
    }

    fun beat(beat: String, stop: Boolean) {
        if (beat.isEmpty()) return
        try {
            Api.get("/api/beat?b=" + Api.enc(beat) + if (stop) "&stop=1" else "")
        } catch (e: Exception) { /* sans importance */ }
    }
}
