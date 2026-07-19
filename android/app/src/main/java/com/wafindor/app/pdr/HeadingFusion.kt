package com.wafindor.app.pdr

import kotlin.math.atan2

/**
 * Complementary filter for the walking direction.
 *
 *  gyro:          smooth and fast, but the integral drifts
 *  magnetometer:  absolute, but noisy and disturbed near steel / electronics
 *
 *  every gyro sample:  heading += yawRate * dt
 *  every mag sample:   heading += gain * (magHeading - heading)
 *
 * With gain 0.02 at 50 Hz the compass pulls drift back within a few seconds,
 * while quick turns follow the gyro. Gravity (low-passed accelerometer) gives
 * the rotation around the vertical axis and tilt-compensates the compass, so
 * the phone doesn't have to be held flat.
 *
 * heading: radians, 0 = north, clockwise positive. Same as backend/app/pdr.py.
 */
class HeadingFusion(
    private val magGain: Double = 0.02,
    private val gravityAlpha: Double = 0.1,
    private val magMinUt: Double = 20.0,
    private val magMaxUt: Double = 70.0,
) {
    var heading: Double? = null
        private set

    private var gravity: Vec3? = null
    private var lastGyroTs: Long? = null

    /** For tests and for "reset heading to north" style features. */
    fun setHeading(h: Double) {
        heading = wrapAngle(h)
    }

    fun updateAcc(ax: Double, ay: Double, az: Double) {
        val g = gravity
        gravity = if (g == null) {
            Vec3(ax, ay, az)
        } else {
            Vec3(
                g.x + gravityAlpha * (ax - g.x),
                g.y + gravityAlpha * (ay - g.y),
                g.z + gravityAlpha * (az - g.z),
            )
        }
    }

    fun updateGyro(ts: Long, gx: Double, gy: Double, gz: Double) {
        val last = lastGyroTs
        lastGyroTs = ts
        val h = heading ?: return
        val g = gravity ?: return
        if (last == null) return
        val dt = (ts - last) / 1000.0
        if (dt <= 0 || dt > 0.5) return // gap in the data, don't integrate garbage
        val gn = g.length
        if (gn < 1e-3) return
        // rotation around "up" is CCW positive, compass heading is CW positive
        val yawRate = (gx * g.x + gy * g.y + gz * g.z) / gn
        heading = wrapAngle(h - yawRate * dt)
    }

    /** Tilt compensated compass heading of the phone's top edge, or null if unusable. */
    fun magHeading(mx: Double, my: Double, mz: Double): Double? {
        val g = gravity ?: return null
        val strength = norm(mx, my, mz)
        if (strength < magMinUt || strength > magMaxUt) return null // magnetic disturbance
        val east = Vec3(mx, my, mz) cross g
        val en = east.length
        if (en < 1e-6) return null
        val e = east / en
        val up = g / g.length
        val north = up cross e
        // same as SensorManager.getRotationMatrix + getOrientation: atan2(E_y, N_y)
        return atan2(e.y, north.y)
    }

    fun updateMag(mx: Double, my: Double, mz: Double) {
        val m = magHeading(mx, my, mz) ?: return
        val h = heading
        heading = if (h == null) m else wrapAngle(h + magGain * wrapAngle(m - h))
    }
}
