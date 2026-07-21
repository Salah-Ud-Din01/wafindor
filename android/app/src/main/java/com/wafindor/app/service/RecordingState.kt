package com.wafindor.app.service

import com.wafindor.app.net.UploadStatus
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

enum class Status { IDLE, STARTING, RECORDING, STOPPING, ERROR }

data class RecordingUi(
    val status: Status = Status.IDLE,
    val sessionId: Int? = null,
    val steps: Int = 0,
    val distanceM: Double = 0.0,
    val headingDeg: Double = 0.0,
    /** x,y pairs in metres (east, north) */
    val path: List<Pair<Float, Float>> = emptyList(),
    val upload: UploadStatus? = null,
    val error: String? = null,
)

/**
 * Shared between [SensorService] and the UI. The service is the only writer.
 * A process-wide StateFlow is enough here, there's one service and one screen.
 */
object RecordingState {
    private val _state = MutableStateFlow(RecordingUi())
    val state: StateFlow<RecordingUi> = _state.asStateFlow()

    fun update(fn: (RecordingUi) -> RecordingUi) = _state.update(fn)
    fun reset(status: Status = Status.IDLE) {
        _state.value = RecordingUi(status = status)
    }
}
