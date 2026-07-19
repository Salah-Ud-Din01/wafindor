package com.wafindor.app.pdr

import kotlin.math.cos
import kotlin.math.sin

data class PdrStep(
    val index: Int,
    val ts: Long,
    val lengthM: Double,
    val headingRad: Double,
    /** metres east of the start */
    val x: Double,
    /** metres north of the start */
    val y: Double,
)

/** On every detected step, move [WeinbergStepLength] metres along the fused heading. */
class PdrEngine(
    private val stepDetector: StepDetector = StepDetector(),
    val stepLength: WeinbergStepLength = WeinbergStepLength(),
    private val headingFusion: HeadingFusion = HeadingFusion(),
) {
    var x = 0.0
        private set
    var y = 0.0
        private set
    var stepCount = 0
        private set
    var distanceM = 0.0
        private set

    val heading: Double get() = headingFusion.heading ?: 0.0

    fun onAcc(ts: Long, ax: Double, ay: Double, az: Double): PdrStep? {
        headingFusion.updateAcc(ax, ay, az)
        val detected = stepDetector.update(ts, ax, ay, az) ?: return null
        val length = stepLength.estimate(detected.aMax, detected.aMin)
        val h = heading
        x += length * sin(h)
        y += length * cos(h)
        val step = PdrStep(stepCount, detected.ts, length, h, x, y)
        stepCount += 1
        distanceM += length
        return step
    }

    fun onGyro(ts: Long, gx: Double, gy: Double, gz: Double) = headingFusion.updateGyro(ts, gx, gy, gz)

    fun onMag(mx: Double, my: Double, mz: Double) = headingFusion.updateMag(mx, my, mz)

    fun reset() {
        stepDetector.reset()
        x = 0.0
        y = 0.0
        stepCount = 0
        distanceM = 0.0
    }
}
