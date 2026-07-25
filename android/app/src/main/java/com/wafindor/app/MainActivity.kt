package com.wafindor.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.wafindor.app.databinding.ActivityMainBinding
import com.wafindor.app.net.ApiClient
import com.wafindor.app.service.RecordingState
import com.wafindor.app.service.RecordingUi
import com.wafindor.app.service.SensorService
import com.wafindor.app.service.Status
import kotlinx.coroutines.launch
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var settings: Settings

    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { startRecording() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        settings = Settings(this)

        binding.serverUrl.setText(settings.serverUrl)
        binding.apiKey.setText(settings.apiKey)
        binding.weinbergK.setText(String.format(Locale.US, "%.2f", settings.weinbergK))

        binding.testButton.setOnClickListener { testConnection() }
        binding.startStopButton.setOnClickListener {
            when (RecordingState.state.value.status) {
                Status.RECORDING -> SensorService.stop(this)
                Status.IDLE, Status.ERROR -> onStartClicked()
                else -> Unit // starting / stopping, wait
            }
        }

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                RecordingState.state.collect { render(it) }
            }
        }
    }

    private fun saveSettings(): Boolean {
        val url = binding.serverUrl.text.toString().trim()
        val key = binding.apiKey.text.toString().trim()
        val k = binding.weinbergK.text.toString().toDoubleOrNull()
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            binding.serverUrl.error = getString(R.string.error_url)
            return false
        }
        if (key.isEmpty()) {
            binding.apiKey.error = getString(R.string.error_key)
            return false
        }
        if (k == null || k !in 0.2..0.9) {
            binding.weinbergK.error = getString(R.string.error_k)
            return false
        }
        settings.serverUrl = url
        settings.apiKey = key
        settings.weinbergK = k
        return true
    }

    private fun testConnection() {
        if (!saveSettings()) return
        binding.connectionStatus.text = getString(R.string.checking)
        lifecycleScope.launch {
            binding.connectionStatus.text = try {
                val me = ApiClient.create(settings.serverUrl, settings.apiKey).me()
                getString(R.string.connected_as, me.name)
            } catch (e: retrofit2.HttpException) {
                if (e.code() == 401) getString(R.string.wrong_key) else "HTTP ${e.code()}"
            } catch (e: Exception) {
                getString(R.string.unreachable, e.message ?: e.javaClass.simpleName)
            }
        }
    }

    private fun onStartClicked() {
        if (!saveSettings()) return
        // the recording notification needs this on android 13+, recording works without it too
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            startRecording()
        }
    }

    private fun startRecording() {
        val name = binding.sessionName.text.toString().trim().ifEmpty { null }
        SensorService.start(this, settings.serverUrl, settings.apiKey, name, settings.weinbergK)
    }

    private fun render(s: RecordingUi) {
        val recording = s.status == Status.RECORDING
        binding.startStopButton.text = getString(
            when (s.status) {
                Status.RECORDING -> R.string.stop
                Status.STARTING -> R.string.starting
                Status.STOPPING -> R.string.stopping
                else -> R.string.start
            },
        )
        binding.startStopButton.isEnabled = s.status != Status.STARTING && s.status != Status.STOPPING
        listOf(binding.serverUrl, binding.apiKey, binding.weinbergK, binding.sessionName, binding.testButton)
            .forEach { it.isEnabled = !recording && s.status != Status.STARTING }

        binding.steps.text = s.steps.toString()
        binding.distance.text = String.format(Locale.US, "%.1f m", s.distanceM)
        binding.heading.text = String.format(Locale.US, "%.0f°", (s.headingDeg + 360) % 360)
        binding.sessionLabel.text = s.sessionId?.let { getString(R.string.session_n, it) } ?: ""
        binding.pathView.setData(s.path, s.headingDeg)

        val up = s.upload
        binding.uploadStatus.text = when {
            up == null -> ""
            up.lastError != null -> getString(R.string.upload_retrying, up.pending, up.lastError)
            else -> getString(R.string.upload_ok, up.sent, up.pending)
        }
        binding.error.isVisible = s.error != null
        binding.error.text = s.error
        if (s.status == Status.ERROR && s.error != null) {
            Toast.makeText(this, s.error, Toast.LENGTH_LONG).show()
            RecordingState.update { it.copy(status = Status.IDLE) } // show the toast once
        }
    }
}
