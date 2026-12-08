package io.github.emmaduch.luciole

import android.app.Application

class LucioleApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Api.init(this)
    }
}
