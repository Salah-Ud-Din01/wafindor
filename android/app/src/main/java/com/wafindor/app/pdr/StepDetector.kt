package com.wafindor.app.pdr

import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

data class DetectedStep(val ts: Long, val aMax: Double, val aMin: Double)

/**
 * Peak detection on the low-pass filtered acceleration magnitude.
 *
 * 1. magnitude of the acc vector, so it works however the phone is held
 * 2. EMA low-pass against jitter, a much slower EMA tracks gravity / offset
 * 3. a step is a local maximum above [peakThreshold] (offset removed), at least
 *    [minIntervalMs] after the previous step, and the signal must have dipped
 *    below [valleyThreshold] since then (one peak per step, not two)
 *
 * Same algorithm as backend/app/pdr.py.
 */
class StepDetector(
    private val alpha: Double = 0.25,
    private val gravityAlpha: Double = 0.02,
    private val peakThreshold: Double = 1.0,
    private val valleyThreshold: Double = -0.4,
    private val minIntervalMs: Long = 280,
) {
    private var filtered: Double? = null
    private var offset = GRAVITY
    private var prev = 0.0
    private var prev2 = 0.0
    private var prevTs = 0L
    private var lastStepTs: Long? = null
    private var armed = true
    private var winMax = Double.NEGATIVE_INFINITY
    private var winMin = Double.POSITIVE_INFINITY

    fun reset() {
        filtered = null
        offset = GRAVITY
        prev = 0.0
        prev2 = 0.0
        prevTs = 0L
        lastStepTs = null
        armed = true
        winMax = Double.NEGATIVE_INFINITY
        winMin = Double.POSITIVE_INFINITY
    }

    fun update(ts: Long, ax: Double, ay: Double, az: Double): DetectedStep? {
        val mag = sqrt(ax * ax + ay * ay + az * az)
        var f = filtered ?: mag.also { offset = it }
        f += alpha * (mag - f)
        filtered = f
        offset += gravityAlpha * (f - offset)
        val value = f - offset

        winMax = max(winMax, f)
        winMin = min(winMin, f)

        if (value < valleyThreshold) armed = true

        var step: DetectedStep? = null
        val isPeak = prev > prev2 && prev >= value
        if (isPeak && armed && prev > peakThreshold) {
            val last = lastStepTs
            if (last == null || prevTs - last >= minIntervalMs) {
                step = DetectedStep(prevTs, winMax, winMin)
                lastStepTs = prevTs
                armed = false
                winMax = Double.NEGATIVE_INFINITY
                winMin = Double.POSITIVE_INFINITY
            }
        }

        prev2 = prev
        prev = value
        prevTs = ts
        return step
    }
}
