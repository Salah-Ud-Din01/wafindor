package com.wafindor.app

import android.content.Context

/** Server url, api key and step length constant, kept in SharedPreferences. */
class Settings(context: Context) {
    private val prefs = context.getSharedPreferences("wafindor", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = prefs.getString("server_url", DEFAULT_URL) ?: DEFAULT_URL
        set(v) = prefs.edit().putString("server_url", v.trim()).apply()

    var apiKey: String
        get() = prefs.getString("api_key", "") ?: ""
        set(v) = prefs.edit().putString("api_key", v.trim()).apply()

    var weinbergK: Double
        get() = prefs.getFloat("weinberg_k", 0.48f).toDouble()
        set(v) = prefs.edit().putFloat("weinberg_k", v.toFloat()).apply()

    companion object {
        // the computer the emulator runs on, with the backend port from docker compose
        const val DEFAULT_URL = "http://10.0.2.2:8000"
    }
}
