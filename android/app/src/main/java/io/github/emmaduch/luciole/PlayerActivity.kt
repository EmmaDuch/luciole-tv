package io.github.emmaduch.luciole

import android.app.PictureInPictureParams
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.util.Rational
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.lifecycleScope
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Le lecteur : plein écran en paysage, image dans l'image, zapping pour le direct,
 * reprise et épisode suivant pour les films et séries (enregistrés sur le serveur, comme à la TV).
 */
@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
class PlayerActivity : ComponentActivity() {

    companion object {
        fun live(ctx: Context, cat: String, ch: Channel) = ctx.startActivity(
            Intent(ctx, PlayerActivity::class.java)
                .putExtra("kind", "live").putExtra("id", ch.id).putExtra("cat", cat).putExtra("title", ch.name)
        )

        fun movie(ctx: Context, id: Long, title: String, fromStart: Boolean = false) = ctx.startActivity(
            Intent(ctx, PlayerActivity::class.java)
                .putExtra("kind", "movie").putExtra("id", id).putExtra("title", title).putExtra("fromStart", fromStart)
        )

        /** Les épisodes à la suite : celui choisi, puis les suivants de la saison. */
        fun episodes(ctx: Context, seriesId: Long, seriesName: String, list: List<Episode>, index: Int, fromStart: Boolean = false) =
            ctx.startActivity(
                Intent(ctx, PlayerActivity::class.java)
                    .putExtra("kind", "episode").putExtra("series", seriesId).putExtra("title", seriesName)
                    .putExtra("queue", list.map { it.id }.toLongArray())
                    .putExtra("labels", list.map { tr("S{s} · É{e}", "s" to it.season, "e" to it.episode) + " — " + it.title }.toTypedArray())
                    .putExtra("index", index).putExtra("fromStart", fromStart)
            )

        fun replay(ctx: Context, ch: Channel, p: Prog) = ctx.startActivity(
            Intent(ctx, PlayerActivity::class.java)
                .putExtra("kind", "replay").putExtra("id", ch.id).putExtra("title", ch.name + " — " + p.title)
                .putExtra("start", p.start).putExtra("stop", p.stop)
        )
    }

    private var player: ExoPlayer? = null
    private lateinit var view: PlayerView
    private lateinit var info: TextView
    private lateinit var zap: LinearLayout

    private var kind = "live"
    private var id = 0L
    private var seriesId = 0L
    private var cat = "all"
    private var queue = LongArray(0)
    private var labels = arrayOf<String>()
    private var index = 0
    private var fromStart = false
    private var beatId = ""
    private var channels: List<Channel> = emptyList()
    private var loopJob: Job? = null
    private var loadJob: Job? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        kind = intent.getStringExtra("kind") ?: "live"
        id = intent.getLongExtra("id", 0)
        seriesId = intent.getLongExtra("series", 0)
        cat = intent.getStringExtra("cat") ?: "all"
        queue = intent.getLongArrayExtra("queue") ?: LongArray(0)
        labels = intent.getStringArrayExtra("labels") ?: arrayOf()
        index = intent.getIntExtra("index", 0)
        fromStart = intent.getBooleanExtra("fromStart", false)
        if (kind == "episode" && queue.isNotEmpty()) id = queue[index.coerceIn(0, queue.size - 1)]

        buildViews()
        hideBars()
        start()
        if (kind == "live") loadChannels()
    }

    private fun dp(v: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

    private fun buildViews() {
        val root = FrameLayout(this)
        root.setBackgroundColor(Color.BLACK)
        view = PlayerView(this)
        view.setShowNextButton(false)
        view.setShowPreviousButton(false)
        // bouton des sous-titres (« CC ») : il ne s'affiche que si le film ou la chaîne en a
        view.setShowSubtitleButton(true)
        view.keepScreenOn = true
        root.addView(view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))

        // en haut à gauche : ce qui est à l'écran (chaîne et programme, ou titre)
        info = TextView(this)
        info.setTextColor(Color.WHITE)
        info.textSize = 15f
        info.setPadding(dp(14), dp(8), dp(14), dp(8))
        info.background = GradientDrawable().apply { cornerRadius = dp(10).toFloat(); setColor(0x99000000.toInt()) }
        val lpInfo = FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        lpInfo.gravity = Gravity.TOP or Gravity.START
        lpInfo.setMargins(dp(16), dp(16), dp(16), 0)
        root.addView(info, lpInfo)

        // direct : chaîne précédente / suivante
        zap = LinearLayout(this)
        zap.orientation = LinearLayout.VERTICAL
        val up = zapButton(android.R.drawable.arrow_up_float) { zapBy(-1) }
        val down = zapButton(android.R.drawable.arrow_down_float) { zapBy(1) }
        zap.addView(up)
        zap.addView(down)
        val lpZap = FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        lpZap.gravity = Gravity.END or Gravity.CENTER_VERTICAL
        lpZap.setMargins(0, 0, dp(16), 0)
        root.addView(zap, lpZap)
        zap.visibility = if (kind == "live") View.VISIBLE else View.GONE

        // les commandes et les infos apparaissent ensemble
        view.setControllerVisibilityListener(PlayerView.ControllerVisibilityListener { v ->
            info.visibility = v
            if (kind == "live") zap.visibility = v
        })
        setContentView(root)
    }

    private fun zapButton(icon: Int, onClick: () -> Unit): ImageButton {
        val b = ImageButton(this)
        b.setImageResource(icon)
        b.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(0x99000000.toInt()) }
        b.setOnClickListener { onClick() }
        val lp = LinearLayout.LayoutParams(dp(56), dp(56))
        lp.setMargins(0, dp(8), 0, dp(8))
        b.layoutParams = lp
        return b
    }

    private fun hideBars() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val c = WindowInsetsControllerCompat(window, window.decorView)
        c.hide(WindowInsetsCompat.Type.systemBars())
        c.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    }

    private fun title(): String = when {
        kind == "episode" && labels.isNotEmpty() ->
            (intent.getStringExtra("title") ?: "") + "\n" + labels[index.coerceIn(0, labels.size - 1)]
        kind == "live" -> {
            val c = channels.firstOrNull { it.id == id }
            val name = c?.name ?: intent.getStringExtra("title") ?: ""
            val p = c?.now
            if (p != null) "$name\n${io.github.emmaduch.luciole.ui.hm(p.start)} – ${io.github.emmaduch.luciole.ui.hm(p.stop)}  ${p.title}" else name
        }
        else -> intent.getStringExtra("title") ?: ""
    }

    /** Demande l'adresse du flux au serveur, puis lance la lecture. */
    private fun start() {
        info.text = title()
        loadJob?.cancel()
        loadJob = lifecycleScope.launch {
            try {
                val p = when (kind) {
                    "replay" -> Data.replay(id, intent.getLongExtra("start", 0), intent.getLongExtra("stop", 0))
                    else -> Data.play(kind, id)
                }
                if (beatId.isNotEmpty() && beatId != p.beat) {
                    val old = beatId
                    withContext(Dispatchers.IO) { Data.beat(old, true) }
                }
                beatId = p.beat
                playUrl(Api.url(p.url) ?: "", if (fromStart) 0.0 else p.start)
                fromStart = false
                startLoop()
            } catch (e: Exception) {
                Toast.makeText(this@PlayerActivity, e.message ?: tr("lecture impossible"), Toast.LENGTH_LONG).show()
                if (kind != "live") finish()
            }
        }
    }

    private fun playUrl(url: String, startSec: Double) {
        val p = player ?: ExoPlayer.Builder(this).build().also { ex ->
            player = ex
            view.player = ex
            ex.addListener(object : Player.Listener {
                override fun onPlaybackStateChanged(state: Int) {
                    if (state == Player.STATE_ENDED) ended()
                }

                override fun onPlayerError(error: PlaybackException) {
                    Toast.makeText(this@PlayerActivity, tr("Lecture impossible : {e}", "e" to error.errorCodeName), Toast.LENGTH_LONG).show()
                }
            })
        }
        val b = MediaItem.Builder().setUri(url)
        if (url.contains(".m3u8")) b.setMimeType(MimeTypes.APPLICATION_M3U8)
        p.setMediaItem(b.build())
        if (startSec > 5) p.seekTo((startSec * 1000).toLong())
        p.prepare()
        p.playWhenReady = true
    }

    /** Toutes les 20 s : la reprise ; toutes les minutes : « la TV lit encore » pour le serveur. */
    private fun startLoop() {
        loopJob?.cancel()
        loopJob = lifecycleScope.launch {
            var n = 0
            while (isActive) {
                delay(20_000)
                n++
                saveProgress()
                if (n % 3 == 0) {
                    val b = beatId
                    withContext(Dispatchers.IO) { Data.beat(b, false) }
                }
            }
        }
    }

    private fun saveProgress() {
        if (kind != "movie" && kind != "episode") return
        val p = player ?: return
        val dur = p.duration
        if (dur <= 0) return
        val pos = p.currentPosition / 1000.0
        val k = kind
        val i = id
        val s = seriesId
        lifecycleScope.launch(Dispatchers.IO) { Data.saveProgress(k, i, s, pos, dur / 1000.0) }
    }

    private fun ended() {
        saveProgress()
        if (kind == "episode" && index + 1 < queue.size) {
            index++
            id = queue[index]
            fromStart = true
            Toast.makeText(this, tr("Épisode suivant : {e}", "e" to labels.getOrElse(index) { "" }), Toast.LENGTH_SHORT).show()
            start()
        } else if (kind != "live") {
            finish()
        }
    }

    private fun loadChannels() {
        lifecycleScope.launch {
            try {
                channels = Data.live(cat)
                info.text = title()
            } catch (e: Exception) { /* sans liste, pas de zapping */ }
        }
    }

    private fun zapBy(d: Int) {
        if (channels.isEmpty()) return
        val i = channels.indexOfFirst { it.id == id }
        val n = ((if (i < 0) 0 else i) + d + channels.size) % channels.size
        id = channels[n].id
        start()
    }

    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        if (player?.isPlaying == true) {
            try {
                enterPictureInPictureMode(PictureInPictureParams.Builder().setAspectRatio(Rational(16, 9)).build())
            } catch (e: Exception) { /* image dans l'image indisponible */ }
        }
    }

    override fun onPictureInPictureModeChanged(inPip: Boolean, newConfig: Configuration) {
        super.onPictureInPictureModeChanged(inPip, newConfig)
        view.useController = !inPip
        info.visibility = if (inPip) View.GONE else View.VISIBLE
        zap.visibility = if (!inPip && kind == "live") View.VISIBLE else View.GONE
    }

    override fun onStop() {
        super.onStop()
        saveProgress()
        // fenêtre image dans l'image fermée, ou appli quittée : on arrête la lecture
        if (!isInPictureInPictureMode) player?.pause()
    }

    override fun onStart() {
        super.onStart()
        hideBars()
    }

    override fun onDestroy() {
        loopJob?.cancel()
        val b = beatId
        if (b.isNotEmpty()) Thread { Data.beat(b, true) }.start()
        player?.release()
        player = null
        super.onDestroy()
    }
}
