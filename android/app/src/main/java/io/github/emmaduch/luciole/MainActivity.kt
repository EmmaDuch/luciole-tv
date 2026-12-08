package io.github.emmaduch.luciole

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import io.github.emmaduch.luciole.ui.LucioleRoot
import io.github.emmaduch.luciole.ui.LucioleTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            LucioleTheme {
                LucioleRoot()
            }
        }
    }
}
