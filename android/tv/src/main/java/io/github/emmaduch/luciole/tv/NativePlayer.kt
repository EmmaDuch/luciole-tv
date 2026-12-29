package io.github.emmaduch.luciole.tv

import android.app.Activity
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.SurfaceView
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.app.AlertDialog
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.widget.EditText
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.widget.FrameLayout
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.common.Tracks
import androidx.media3.common.VideoSize
import androidx.media3.common.text.CueGroup
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.extractor.DefaultExtractorsFactory
import androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory
import androidx.media3.ui.AspectRatioFrameLayout
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Le lecteur d'Android, présenté à la page comme le lecteur de Samsung (voir tv/js/androidtv.js).
 *
 * Les appels de la page arrivent sur un fil à part (JavascriptInterface) : les ordres sont renvoyés sur le fil
 * principal, et les questions (état, position, pistes) lisent un relevé tenu à jour par le fil principal.
 */
@OptIn(UnstableApi::class)
class NativePlayer(
    private val activity: Activity,
    private val web: WebView,
    private val area: FrameLayout,
    private val box: AspectRatioFrameLayout,
    private val surface: SurfaceView,
) {
    private val main = Handler(Looper.getMainLooper())
    private var exo: ExoPlayer? = null
    private var url = ""
    private var bufferSec = 0
    private var prepared = false
    private var buffering = false
    private var subsOff = false
    private var tracks: Tracks = Tracks.EMPTY

    /** une piste, d'après son numéro donné à la page */
    private class Ref(val type: Int, val group: Tracks.Group, val track: Int)
    private var refs: List<Ref> = emptyList()

    // relevé lu par la page
    @Volatile private var stateStr = "NONE"
    @Volatile private var posMs = 0L
    @Volatile private var durMs = 0L
    @Volatile private var tracksJson = "[]"
    @Volatile private var currentJson = "[]"

    private val ticker = object : Runnable {
        override fun run() {
            exo?.let {
                posMs = max(0L, it.currentPosition)
                if (it.isPlaying) ev("time", posMs)
            }
            main.postDelayed(this, 500)
        }
    }

    init {
        main.post(ticker)
    }

    // ------------------------------------------------------------------ vers la page
    private fun ev(name: String, a: Any? = null, b: Any? = null) {
        fun js(v: Any?): String = when (v) {
            null -> "null"
            is String -> JSONObject.quote(v)
            is Number, is Boolean -> v.toString()
            else -> JSONObject.quote(v.toString())
        }
        val code = "window.__lucioleAV && __lucioleAV.ev(${js(name)},${js(a)},${js(b)})"
        main.post { web.evaluateJavascript(code, null) }
    }

    private fun ui(block: () -> Unit) {
        main.post { try { block() } catch (e: Exception) { ev("error", e.javaClass.simpleName) } }
    }

    // ------------------------------------------------------------------ lecture
    private fun doOpen(u: String) {
        doClose()
        url = u
        bufferSec = 0
        stateStr = "IDLE"
    }

    private fun doPrepare() {
        if (url.isEmpty()) return
        exo?.release()
        prepared = false
        buffering = false
        subsOff = false

        val http = DefaultHttpDataSource.Factory()
            .setAllowCrossProtocolRedirects(true)
            .setConnectTimeoutMs(15_000)
            .setReadTimeoutMs(20_000)
        val extractors = DefaultExtractorsFactory()
            .setTsExtractorFlags(DefaultTsPayloadReaderFactory.FLAG_ALLOW_NON_IDR_KEYFRAMES)
        val load = DefaultLoadControl.Builder().apply {
            if (bufferSec > 0) {
                // direct : on démarre après « bufferSec » secondes de flux, comme le lecteur de Samsung
                val start = bufferSec * 1000
                setBufferDurationsMs(max(15_000, start + 5_000), 50_000, start, max(start, 2_000))
            }
        }.build()
        val renderers = DefaultRenderersFactory(activity)
            .setEnableDecoderFallback(true)

        val p = ExoPlayer.Builder(activity, renderers)
            .setMediaSourceFactory(DefaultMediaSourceFactory(http, extractors))
            .setLoadControl(load)
            .build()
        exo = p
        p.setVideoSurfaceView(surface)
        p.addListener(listener)
        p.playWhenReady = false

        val item = MediaItem.Builder().setUri(url)
        if (url.substringBefore('?').lowercase().endsWith(".m3u8")) item.setMimeType(MimeTypes.APPLICATION_M3U8)
        p.setMediaItem(item.build())
        p.prepare()
    }

    private fun doClose() {
        exo?.let {
            it.removeListener(listener)
            it.release()
        }
        exo = null
        url = ""
        prepared = false
        buffering = false
        stateStr = "NONE"
        posMs = 0; durMs = 0
        tracks = Tracks.EMPTY; refs = emptyList(); tracksJson = "[]"; currentJson = "[]"
        area.visibility = View.GONE
        keepScreenOn(false)
    }

    private fun keepScreenOn(on: Boolean) {
        if (on) activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private val listener = object : Player.Listener {
        override fun onPlaybackStateChanged(state: Int) {
            val p = exo ?: return
            when (state) {
                Player.STATE_READY -> {
                    durMs = if (p.isCurrentMediaItemLive || p.duration == C.TIME_UNSET) 0L else p.duration
                    if (!prepared) {
                        prepared = true
                        stateStr = "READY"
                        ev("prepared")
                    } else if (buffering) {
                        buffering = false
                        ev("bufend")
                    }
                }
                Player.STATE_BUFFERING -> if (prepared && !buffering) {
                    buffering = true
                    ev("bufstart")
                }
                Player.STATE_ENDED -> {
                    stateStr = "IDLE"
                    ev("ended")
                }
                else -> {}
            }
        }

        override fun onIsPlayingChanged(isPlaying: Boolean) {
            if (isPlaying) stateStr = "PLAYING" else if (prepared && stateStr == "PLAYING") stateStr = "PAUSED"
            keepScreenOn(isPlaying)
        }

        override fun onPlayerError(error: PlaybackException) {
            ev("error", error.errorCodeName)
        }

        override fun onTracksChanged(t: Tracks) {
            tracks = t
            describeTracks()
        }

        override fun onVideoSizeChanged(v: VideoSize) {
            if (v.width > 0 && v.height > 0) box.setAspectRatio(v.width * v.pixelWidthHeightRatio / v.height)
            describeTracks()
        }

        override fun onCues(cues: CueGroup) {
            if (subsOff) return
            val text = cues.cues.mapNotNull { it.text?.toString() }.joinToString("\n")
            ev("subtitle", text, 0)
        }
    }

    /** les pistes, au format de getTotalTrackInfo / getCurrentStreamInfo de Samsung */
    private fun describeTracks() {
        val all = JSONArray()
        val cur = JSONArray()
        val list = mutableListOf<Ref>()
        val p = exo
        for (g in tracks.groups) {
            val type = when (g.type) {
                C.TRACK_TYPE_VIDEO -> "VIDEO"
                C.TRACK_TYPE_AUDIO -> "AUDIO"
                C.TRACK_TYPE_TEXT -> "TEXT"
                else -> continue
            }
            for (i in 0 until g.length) {
                val f = g.getTrackFormat(i)
                val extra = JSONObject()
                    .put("language", f.language ?: "")
                    .put("Channels", max(0, f.channelCount))
                    .put("fourCC", f.codecs ?: f.sampleMimeType ?: "")
                if (g.type == C.TRACK_TYPE_VIDEO) {
                    val vs = p?.videoSize
                    extra.put("Width", if (vs != null && vs.width > 0) vs.width else max(0, f.width))
                    extra.put("Height", if (vs != null && vs.height > 0) vs.height else max(0, f.height))
                }
                val o = JSONObject().put("index", list.size).put("type", type).put("extra_info", extra.toString())
                list.add(Ref(g.type, g, i))
                all.put(o)
                if (g.isTrackSelected(i) && !(g.type == C.TRACK_TYPE_TEXT && subsOff)) cur.put(o)
            }
        }
        refs = list
        tracksJson = all.toString()
        currentJson = cur.toString()
    }

    private fun doRect(x: Double, y: Double, w: Double, h: Double) {
        val s = (if (web.width > 0) web.width else activity.resources.displayMetrics.widthPixels) / 1920.0
        val lp = FrameLayout.LayoutParams((w * s).roundToInt(), (h * s).roundToInt())
        lp.leftMargin = (x * s).roundToInt()
        lp.topMargin = (y * s).roundToInt()
        area.layoutParams = lp
        area.visibility = View.VISIBLE
    }

    private fun doSelect(type: String, index: Int) {
        val p = exo ?: return
        val r = refs.getOrNull(index) ?: return
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
            .setOverrideForType(TrackSelectionOverride(r.group.mediaTrackGroup, r.track))
            .setTrackTypeDisabled(r.type, false)
            .build()
        if (type == "TEXT") subsOff = false
    }

    private fun doSilent(off: Boolean) {
        val p = exo ?: return
        subsOff = off
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, off)
            .build()
        if (off) ev("subtitle", "", 0)
        describeTracks()
    }

    /** fenêtre de saisie Android : le texte part dans le champ de la page au fur et à mesure */
    private var editor: AlertDialog? = null

    private fun showEditor(value: String, label: String, hint: String, mode: String) {
        editor?.dismiss()
        var done = false
        val field = EditText(activity).apply {
            setText(value)
            setSelection(value.length)
            this.hint = hint
            isSingleLine = true
            inputType = if (mode == "numeric") InputType.TYPE_CLASS_NUMBER
            else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = EditorInfo.IME_ACTION_DONE or EditorInfo.IME_FLAG_NO_EXTRACT_UI
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: Editable?) {
                    js("__lucioleAV.edit(" + JSONObject.quote(s?.toString() ?: "") + ")")
                }
            })
        }
        fun finish(ok: Boolean) {
            if (done) return
            done = true
            js("__lucioleAV.editDone(" + ok + "," + JSONObject.quote(field.text.toString()) + ")")
        }
        val pad = (24 * activity.resources.displayMetrics.density).roundToInt()
        val frame = FrameLayout(activity).apply { setPadding(pad, pad / 2, pad, 0); addView(field) }
        val d = AlertDialog.Builder(activity)
            .setTitle(label.ifBlank { hint })
            .setView(frame)
            .setPositiveButton(android.R.string.ok) { _, _ -> finish(true) }
            .setNegativeButton(android.R.string.cancel) { _, _ -> finish(false) }
            .setOnCancelListener { finish(false) }
            .create()
        field.setOnEditorActionListener { _, action, _ ->
            if (action == EditorInfo.IME_ACTION_DONE) { finish(true); d.dismiss(); true } else false
        }
        d.setOnDismissListener { finish(true) }
        d.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE)
        d.show()
        field.requestFocus()
        editor = d
    }

    private fun js(code: String) {
        main.post { web.evaluateJavascript("window.__lucioleAV && $code", null) }
    }

    fun pauseInBackground() { main.post { exo?.pause() } }

    fun release() {
        main.removeCallbacks(ticker)
        doClose()
    }

    // ------------------------------------------------------------------ appels de la page
    val bridge = object {
        @JavascriptInterface fun open(u: String) = ui { doOpen(u) }
        @JavascriptInterface fun setBuffer(kind: String, sec: Double) = ui {
            if (kind.contains("FOR_PLAY")) bufferSec = sec.roundToInt().coerceIn(0, 30)
        }
        @JavascriptInterface fun prepare() = ui { doPrepare() }
        @JavascriptInterface fun play() = ui { exo?.play() }
        @JavascriptInterface fun pause() = ui { exo?.pause() }
        @JavascriptInterface fun stop() = ui { exo?.stop(); stateStr = "IDLE" }
        @JavascriptInterface fun close() = ui { doClose() }
        @JavascriptInterface fun seek(ms: Double) = ui {
            exo?.seekTo(ms.toLong())
            posMs = ms.toLong()
            ev("seeked")
        }
        @JavascriptInterface fun state(): String = stateStr
        @JavascriptInterface fun duration(): Double = durMs.toDouble()
        @JavascriptInterface fun position(): Double = posMs.toDouble()
        @JavascriptInterface fun rect(x: Double, y: Double, w: Double, h: Double) = ui { doRect(x, y, w, h) }
        @JavascriptInterface fun display(mode: String) = ui {
            box.resizeMode = if (mode.contains("FULL_SCREEN")) AspectRatioFrameLayout.RESIZE_MODE_FILL
            else AspectRatioFrameLayout.RESIZE_MODE_FIT
        }
        @JavascriptInterface fun tracks(): String = tracksJson
        @JavascriptInterface fun current(): String = currentJson
        @JavascriptInterface fun selectTrack(type: String, index: Double) = ui { doSelect(type, index.toInt()) }
        @JavascriptInterface fun silentSubtitle(off: Boolean) = ui { doSilent(off) }
        @JavascriptInterface fun model(): String = listOf(Build.MANUFACTURER, Build.MODEL)
            .filter { it.isNotBlank() }.distinct().joinToString(" ")
        @JavascriptInterface fun exit() = ui { activity.finish() }
        @JavascriptInterface fun edit(value: String, label: String, hint: String, mode: String) = ui {
            showEditor(value, label, hint, mode)
        }
    }
}
