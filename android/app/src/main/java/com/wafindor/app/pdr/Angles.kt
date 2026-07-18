package com.wafindor.app.pdr

import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/** Wrap an angle to (-pi, pi]. */
fun wrapAngle(a: Double): Double = atan2(sin(a), cos(a))

internal fun norm(x: Double, y: Double, z: Double) = sqrt(x * x + y * y + z * z)

internal data class Vec3(val x: Double, val y: Double, val z: Double) {
    val length get() = norm(x, y, z)
    operator fun div(s: Double) = Vec3(x / s, y / s, z / s)
    infix fun cross(o: Vec3) = Vec3(y * o.z - z * o.y, z * o.x - x * o.z, x * o.y - y * o.x)
    infix fun dot(o: Vec3) = x * o.x + y * o.y + z * o.z
}

const val GRAVITY = 9.81
