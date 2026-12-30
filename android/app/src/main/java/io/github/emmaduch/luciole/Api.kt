package io.github.emmaduch.luciole

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** Erreur renvoyée par le serveur Luciole (le message vient du serveur, ou de tr()). */
class ApiException(val status: Int, message: String) : Exception(message)

/**
 * Le serveur Luciole : la même API que l'application de la TV Samsung.
 * Deux adresses possibles, « À la maison » et « À l'extérieur » (VPN) : la première qui répond est utilisée.
 */
object Api {
    private lateinit var prefs: SharedPreferences

    /** Adresse retenue pour cette session (http://192.168.1.x:8765). */
    @Volatile
    var base: String = ""
        private set

    fun init(ctx: Context) {
        prefs = ctx.getSharedPreferences("luciole", Context.MODE_PRIVATE)
    }

    val home: String get() = prefs.getString("home", "") ?: ""
    val away: String get() = prefs.getString("away", "") ?: ""
    val token: String get() = prefs.getString("token", "") ?: ""
    fun configured(): Boolean = home.isNotEmpty() || away.isNotEmpty()

    fun save(home: String, away: String, token: String) {
        prefs.edit()
            .putString("home", normalize(home))
            .putString("away", normalize(away))
            .putString("token", token.trim())
            .apply()
        base = ""
    }

    fun forget() {
        prefs.edit().clear().apply()
        base = ""
    }

    /** « 192.168.1.20 » → « http://192.168.1.20:8765 » */
    fun normalize(addr: String): String {
        var a = addr.trim().trimEnd('/')
        if (a.isEmpty()) return ""
        if (!a.startsWith("http://", true) && !a.startsWith("https://", true)) a = "http://$a"
        val host = a.substringAfter("://")
        if (!Regex(":\\d+$").containsMatchIn(host.substringBefore('/'))) {
            a = if (host.contains('/')) a.replaceFirst(host.substringBefore('/'), host.substringBefore('/') + ":8765")
            else "$a:8765"
        }
        return a
    }

    /** Essaie la maison puis l'extérieur ; garde la première adresse qui répond. */
    fun connect(): JSONObject {
        var last: Exception? = null
        for (b in listOf(home, away).filter { it.isNotEmpty() }) {
            try {
                val st = JSONObject(request("GET", "/api/status", null, b, 4000))
                base = b
                return st
            } catch (e: Exception) {
                last = e
            }
        }
        throw last ?: ApiException(0, tr("aucune adresse de serveur"))
    }

    /** Teste une adresse précise (écran de connexion). */
    fun test(addr: String, tok: String): JSONObject {
        return JSONObject(request("GET", "/api/status", null, normalize(addr), 5000, tok))
    }

    fun isHome(): Boolean = base.isNotEmpty() && base == home

    fun get(path: String): JSONObject = JSONObject(retrying { request("GET", path, null) })
    fun getArray(path: String): JSONArray = JSONArray(retrying { request("GET", path, null) })
    fun post(path: String, body: JSONObject): JSONObject = JSONObject(retrying { request("POST", path, body) })

    /**
     * Le téléphone a changé de réseau (Wi-Fi de la maison → 4G et VPN, ou l'inverse) : l'adresse retenue ne répond
     * plus. On cherche à nouveau celle qui répond (maison, puis extérieur) et on réessaie une fois.
     */
    private fun retrying(call: () -> String): String {
        try {
            return call()
        } catch (e: ApiException) {
            if (e.status != 0 || !configured()) throw e
            try {
                connect()
            } catch (e2: Exception) {
                throw e
            }
            return call()
        }
    }

    /** Une image ou un fichier du serveur (« /img?… », « /media/… ») : l'adresse complète, jeton compris. */
    fun url(path: String?): String? {
        if (path.isNullOrEmpty()) return null
        if (path.startsWith("http://") || path.startsWith("https://")) return path
        var u = base + path
        if (token.isNotEmpty()) u += (if (u.contains('?')) "&" else "?") + "token=" + enc(token)
        return u
    }

    fun enc(s: String): String = URLEncoder.encode(s, "UTF-8")

    private fun request(
        method: String, path: String, body: JSONObject?, b: String = base,
        timeout: Int = 15000, tok: String = token
    ): String {
        if (b.isEmpty()) throw ApiException(0, tr("serveur non connecté"))
        val conn = URL(b + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = timeout
            conn.readTimeout = if (timeout < 15000) timeout else 30000
            conn.setRequestProperty("Accept", "application/json")
            if (tok.isNotEmpty()) conn.setRequestProperty("X-Luciole-Token", tok)
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = conn.responseCode
            val stream = if (code < 400) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            if (code >= 400) {
                val msg = try {
                    JSONObject(text).optString("error")
                } catch (e: Exception) {
                    ""
                }
                throw ApiException(
                    code, when {
                        code == 423 -> tr("verrouillé par le code parental")
                        code == 401 -> tr("mot de passe du serveur refusé")
                        msg.isNotEmpty() -> msg
                        else -> tr("erreur {n}", "n" to code)
                    }
                )
            }
            return text
        } catch (e: ApiException) {
            throw e
        } catch (e: java.net.SocketTimeoutException) {
            throw ApiException(0, tr("le serveur ne répond pas"))
        } catch (e: java.io.IOException) {
            throw ApiException(0, tr("serveur injoignable"))
        } finally {
            conn.disconnect()
        }
    }
}
