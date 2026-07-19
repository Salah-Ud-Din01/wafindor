package com.wafindor.app.pdr

import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.random.Random

/**
 * Fake but plausible sensor data, same as backend/tests/synthetic.py.
 * Phone flat, screen up, top edge pointing where the person walks.
 */
data class Sample(val sensor: String, val ts: Long, val x: Double, val y: Double, val z: Double)

object SyntheticWalk {
    private val EARTH = Triple(0.0, 22.0, -40.0) // east, north, up (uT)

    fun magFor(h: Double): Triple<Double, Double, Double> {
        val (e, n, u) = EARTH
        return Triple(e * cos(h) - n * sin(h), e * sin(h) + n * cos(h), u)
    }

    /** segments: (steps, heading in degrees) */
    fun path(
        segments: List<Pair<Int, Double>>,
        rateHz: Int = 50,
        stepHz: Double = 1.8,
        bounce: Double = 2.5,
        noise: Double = 0.15,
        turnS: Double = 1.0,
        seed: Int = 1,
    ): List<Sample> {
        val rnd = Random(seed)
        fun gauss(sd: Double): Double {
            // box-muller
            val u1 = rnd.nextDouble().coerceAtLeast(1e-12)
            val u2 = rnd.nextDouble()
            return sd * kotlin.math.sqrt(-2 * kotlin.math.ln(u1)) * cos(2 * PI * u2)
        }

        val dt = 1.0 / rateHz
        val out = ArrayList<Sample>()
        var t = 0.0
        var heading = Math.toRadians(segments.first().second)
        val t0 = 1_700_000_000_000L

        fun emit(accExtra: Double, gyroZ: Double) {
            val ts = t0 + Math.round(t * 1000)
            out += Sample("acc", ts, gauss(noise), gauss(noise) + 0.3 * accExtra, GRAVITY + accExtra + gauss(noise))
            out += Sample("gyro", ts, gauss(0.01), gauss(0.01), gyroZ + gauss(0.01))
            val (mx, my, mz) = magFor(heading)
            out += Sample("mag", ts, mx + gauss(0.8), my + gauss(0.8), mz + gauss(0.8))
        }

        repeat(rateHz) { emit(0.0, 0.0); t += dt }
        segments.forEachIndexed { i, (steps, deg) ->
            val target = Math.toRadians(deg)
            if (i > 0) {
                val diff = atan2(sin(target - heading), cos(target - heading))
                val rate = diff / turnS
                repeat((turnS * rateHz).toInt()) {
                    heading += rate * dt
                    emit(0.0, -rate) // gyro z is CCW positive, heading CW
                    t += dt
                }
            }
            heading = target
            val n = (steps / stepHz * rateHz).toInt()
            for (k in 0 until n) {
                val phase = 2 * PI * stepHz * k * dt
                emit(-bounce * cos(phase), 0.0)
                t += dt
            }
        }
        repeat(rateHz) { emit(0.0, 0.0); t += dt }
        return out
    }
}

fun PdrEngine.run(samples: List<Sample>): List<PdrStep> {
    val steps = ArrayList<PdrStep>()
    for (s in samples) {
        when (s.sensor) {
            "acc" -> onAcc(s.ts, s.x, s.y, s.z)?.let { steps += it }
            "gyro" -> onGyro(s.ts, s.x, s.y, s.z)
            "mag" -> onMag(s.x, s.y, s.z)
        }
    }
    return steps
}
