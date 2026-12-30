package io.github.emmaduch.luciole.tv

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.SurfaceView
import android.view.View
import android.view.ViewGroup
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.ui.AspectRatioFrameLayout

/**
 * Luciole pour Android TV.
 *
 * L'écran est fait de deux couches :
 * - dessous, la vidéo (Media3 / ExoPlayer, dans un SurfaceView) ;
 * - dessus, l'appli de la TV Samsung (dossier tv/ du dépôt), dans un WebView transparent.
 * js/androidtv.js imite les API Samsung et parle au lecteur par l'objet LucioleNative (NativePlayer).
 */
@OptIn(UnstableApi::class)
class MainActivity : Activity() {

    private lateinit var web: WebView
    private lateinit var player: NativePlayer

    @SuppressLint("SetJavaScriptEnabled")
    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }

        // le rectangle demandé par la page, et dedans la vidéo à ses proportions, centrée
        // (un film en 2,39:1 ne colle plus en haut de l'écran)
        val videoArea = FrameLayout(this).apply { visibility = View.GONE }
        val videoBox = AspectRatioFrameLayout(this)
        val surface = SurfaceView(this)
        videoBox.addView(surface, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        videoArea.addView(videoBox, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT, Gravity.CENTER))
        root.addView(videoArea, FrameLayout.LayoutParams(0, 0))

        web = WebView(this)
        root.addView(web, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        setContentView(root)

        web.setBackgroundColor(Color.TRANSPARENT)
        web.isFocusable = true
        web.isFocusableInTouchMode = true
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = true
            allowFileAccessFromFileURLs = true
            allowUniversalAccessFromFileURLs = true
            mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
            // la page fait 1920 × 1080 (meta viewport) : elle est mise à l'échelle de l'écran
            useWideViewPort = true
            loadWithOverviewMode = true
            setSupportZoom(false)
            builtInZoomControls = false
            textZoom = 100
            cacheMode = WebSettings.LOAD_NO_CACHE
        }
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            // l'appli ne quitte jamais ses propres pages
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) =
                !request.url.toString().startsWith("file:///android_asset/")
        }
        // version d'essai : la page s'inspecte depuis un PC (chrome://inspect), téléviseur branché par adb
        WebView.setWebContentsDebuggingEnabled(true)

        player = NativePlayer(this, web, videoArea, videoBox, surface)
        web.addJavascriptInterface(player.bridge, "LucioleNative")
        web.loadUrl("file:///android_asset/index.html")
        web.requestFocus()
    }

    /** Touches qu'Android ne donne pas à la page, ou pas avec le code de la télécommande Samsung. */
    private fun tizenCode(keyCode: Int): Int? = when (keyCode) {
        KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_ESCAPE -> 10009
        KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_HEADSETHOOK -> 10252
        KeyEvent.KEYCODE_MEDIA_PLAY -> 415
        KeyEvent.KEYCODE_MEDIA_PAUSE -> 19
        KeyEvent.KEYCODE_MEDIA_STOP -> 413
        KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> 417
        KeyEvent.KEYCODE_MEDIA_REWIND -> 412
        KeyEvent.KEYCODE_CHANNEL_UP, KeyEvent.KEYCODE_PAGE_UP, KeyEvent.KEYCODE_MEDIA_NEXT -> 427
        KeyEvent.KEYCODE_CHANNEL_DOWN, KeyEvent.KEYCODE_PAGE_DOWN, KeyEvent.KEYCODE_MEDIA_PREVIOUS -> 428
        KeyEvent.KEYCODE_PROG_RED -> 403
        KeyEvent.KEYCODE_PROG_GREEN -> 404
        KeyEvent.KEYCODE_PROG_YELLOW -> 405
        KeyEvent.KEYCODE_PROG_BLUE -> 406
        // la touche « menu » (≡) des télécommandes Android : celle des infos et des options
        KeyEvent.KEYCODE_INFO, KeyEvent.KEYCODE_MENU -> 457
        KeyEvent.KEYCODE_GUIDE, KeyEvent.KEYCODE_TV_INPUT -> 458
        else -> null
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        // version d'essai : chaque touche reçue par Android, dans le journal à l'écran
        val act = when (event.action) { KeyEvent.ACTION_DOWN -> "v"; KeyEvent.ACTION_UP -> "^"; else -> "?" }
        val name = KeyEvent.keyCodeToString(event.keyCode).removePrefix("KEYCODE_")
        web.evaluateJavascript("window.__lucioleDbg && __lucioleDbg('AND $act $name r${event.repeatCount}" +
            (if (event.isLongPress) " long" else "") + "')", null)
        // OK : appuyé, répété tant qu'il est tenu, relâché. Laissé au WebView, un appui long ouvrait son menu
        // contextuel (au milieu de l'écran) au lieu de l'appui long de Luciole.
        if (event.keyCode == KeyEvent.KEYCODE_DPAD_CENTER || event.keyCode == KeyEvent.KEYCODE_ENTER ||
            event.keyCode == KeyEvent.KEYCODE_NUMPAD_ENTER) {
            // Android répète la touche tant qu'elle est tenue (r1, r2…) ; la télécommande Samsung ne le fait pas,
            // et Luciole prendrait chaque répétition pour un nouvel appui (le menu ouvert par l'appui long se
            // refermait aussitôt, un bouton du lecteur était actionné 20 fois). On n'envoie que l'appui et le relâchement :
            // Luciole reconnaît l'appui long à la durée, comme sur la Samsung.
            if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount > 0) return true
            val type = if (event.action == KeyEvent.ACTION_UP) "keyup" else "keydown"
            web.evaluateJavascript("window.__lucioleAV && __lucioleAV.key(13, '$type')", null)
            return true
        }
        val code = tizenCode(event.keyCode) ?: return super.dispatchKeyEvent(event)
        if (event.action == KeyEvent.ACTION_DOWN) {
            web.evaluateJavascript("window.__lucioleAV && __lucioleAV.key($code)", null)
        }
        return true
    }

    // Accueil, mise en veille : la page le voit (visibilitychange) et arrête la lecture elle-même
    override fun onPause() {
        super.onPause()
        web.onPause()
    }

    override fun onResume() {
        super.onResume()
        web.onResume()
    }

    override fun onStop() {
        super.onStop()
        player.pauseInBackground()
    }

    override fun onDestroy() {
        player.release()
        web.destroy()
        super.onDestroy()
    }
}
