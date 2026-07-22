package com.wafindor.app.net

import com.google.gson.annotations.SerializedName

data class DeviceOut(
    val id: Int,
    val name: String,
    val model: String?,
)

data class SessionCreate(val name: String?)

data class SessionOut(
    val id: Int,
    @SerializedName("device_id") val deviceId: Int,
    val status: String,
    @SerializedName("step_count") val stepCount: Int,
    @SerializedName("distance_m") val distanceM: Double,
)

data class ReadingIn(
    val sensor: String,
    val ts: Long,
    val x: Double,
    val y: Double,
    val z: Double,
)

data class StepIn(
    val index: Int,
    val ts: Long,
    @SerializedName("length_m") val lengthM: Double,
    @SerializedName("heading_rad") val headingRad: Double,
)

data class PositionIn(
    val ts: Long,
    val x: Double,
    val y: Double,
    val z: Double = 0.0,
    @SerializedName("heading_rad") val headingRad: Double = 0.0,
    @SerializedName("step_index") val stepIndex: Int? = null,
)

data class ReadingBatch(val readings: List<ReadingIn>)
data class StepBatch(val steps: List<StepIn>)
data class PositionBatch(val positions: List<PositionIn>)

data class IngestResult(val received: Int, val inserted: Int)
