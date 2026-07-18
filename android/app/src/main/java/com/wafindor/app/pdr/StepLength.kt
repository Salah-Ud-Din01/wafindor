package com.wafindor.app.pdr

import kotlin.math.pow

/**
 * Weinberg (2002): L = K * (aMax - aMin)^(1/4)
 *
 * The vertical bounce of the hip grows with step length, and the 4th root
 * matches that relation surprisingly well. K depends on the person (leg length),
 * roughly 0.4..0.55 for acc in m/s^2. Calibrate it by walking a known distance.
 */
class WeinbergStepLength(
    var k: Double = 0.48,
    private val minM: Double = 0.3,
    private val maxM: Double = 1.2,
) {
    fun estimate(aMax: Double, aMin: Double): Double {
        val diff = (aMax - aMin).coerceAtLeast(0.0)
        return (k * diff.pow(0.25)).coerceIn(minM, maxM)
    }
}
