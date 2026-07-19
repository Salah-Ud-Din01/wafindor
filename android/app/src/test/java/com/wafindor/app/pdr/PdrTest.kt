package com.wafindor.app.pdr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.sin

class PdrTest {

    @Test
    fun wrapAngle_staysInRange() {
        assertEquals(0.0, wrapAngle(0.0), 1e-12)
        assertEquals(PI, abs(wrapAngle(3 * PI)), 1e-9)
        assertEquals(PI / 2, wrapAngle(-3 * PI / 2), 1e-9)
        assertEquals(0.1, wrapAngle(2 * PI + 0.1), 1e-9)
    }

    @Test
    fun stepDetector_countsSteps() {
        for (n in listOf(5, 20, 50)) {
            val det = StepDetector()
            val count = SyntheticWalk.path(listOf(n to 0.0))
                .filter { it.sensor == "acc" }
                .count { det.update(it.ts, it.x, it.y, it.z) != null }
            assertEquals("steps for n=$n", n, count)
        }
    }

    @Test
    fun stepDetector_ignoresStandingStill() {
        val det = StepDetector()
        val steps = (0 until 500).mapNotNull { i ->
            det.update(1000L + i * 20, 0.05, 0.02, GRAVITY + 0.1 * sin(i.toDouble()))
        }
        assertTrue(steps.isEmpty())
    }

    @Test
    fun stepDetector_minInterval() {
        // two peaks 80 ms apart (shaking the phone) are at most one step
        val det = StepDetector(alpha = 1.0)
        val signal = listOf(0.0, 3.0, 0.0, -2.0, 0.0, 3.0, 0.0, -2.0, 0.0)
        val hits = signal.mapIndexedNotNull { i, v -> det.update(i * 20L, 0.0, 0.0, GRAVITY + v) }
        assertEquals(1, hits.size)
    }

    @Test
    fun weinberg() {
        val model = WeinbergStepLength(k = 0.5)
        assertEquals(1.0, model.estimate(GRAVITY + 8, GRAVITY - 8), 1e-9) // 16^(1/4) = 2
        assertEquals(0.3, model.estimate(GRAVITY, GRAVITY), 1e-9)
        assertEquals(1.2, model.estimate(GRAVITY + 500, GRAVITY - 500), 1e-9)
    }

    @Test
    fun compass_flatPhone() {
        val hf = HeadingFusion()
        hf.updateAcc(0.0, 0.0, GRAVITY)
        for (deg in listOf(0.0, 45.0, 90.0, 180.0, -90.0)) {
            val (mx, my, mz) = SyntheticWalk.magFor(Math.toRadians(deg))
            val h = hf.magHeading(mx, my, mz)!!
            assertEquals(0.0, wrapAngle(h - Math.toRadians(deg)), 1e-9)
        }
    }

    @Test
    fun compass_rejectsDisturbance() {
        val hf = HeadingFusion()
        hf.updateAcc(0.0, 0.0, GRAVITY)
        assertNull(hf.magHeading(300.0, 0.0, 0.0))
    }

    @Test
    fun gyro_turnRight() {
        val hf = HeadingFusion(magGain = 0.0)
        hf.updateAcc(0.0, 0.0, GRAVITY)
        hf.setHeading(0.0)
        // -0.5 rad/s around z (clockwise from above) for 2 s -> +1 rad
        for (i in 0..100) hf.updateGyro(i * 20L, 0.0, 0.0, -0.5)
        assertEquals(1.0, hf.heading!!, 1e-6)
    }

    @Test
    fun fusion_correctsGyroDrift() {
        val hf = HeadingFusion(magGain = 0.02)
        hf.updateAcc(0.0, 0.0, GRAVITY)
        val (mx, my, mz) = SyntheticWalk.magFor(0.0)
        hf.updateMag(mx, my, mz)
        // gyro bias 0.05 rad/s for a minute: pure integration would be 3 rad off
        for (i in 1 until 50 * 60) {
            hf.updateGyro(i * 20L, 0.0, 0.0, 0.05)
            hf.updateMag(mx, my, mz)
        }
        assertTrue(abs(hf.heading!!) < Math.toRadians(5.0))
    }

    @Test
    fun pdr_straightLineNorth() {
        val engine = PdrEngine()
        val steps = engine.run(SyntheticWalk.path(listOf(30 to 0.0)))
        assertEquals(30, steps.size)
        assertEquals(engine.distanceM, engine.y, engine.distanceM * 0.02)
        assertTrue(abs(engine.x) < 0.5)
        val perStep = engine.distanceM / 30
        assertTrue("step length $perStep", perStep in 0.5..0.9)
    }

    @Test
    fun pdr_squareReturnsHome() {
        val engine = PdrEngine()
        val steps = engine.run(SyntheticWalk.path(listOf(15 to 0.0, 15 to 90.0, 15 to 180.0, 15 to 270.0)))
        assertEquals(60, steps.size)
        val side = engine.distanceM / 4
        assertTrue(hypot(engine.x, engine.y) < 0.2 * side)
    }

    @Test
    fun pdr_matchesBackendImplementation() {
        // Same input through backend/app/pdr.py gives exactly this distance
        // (acc noise 0 so both random generators drop out). If the two
        // implementations ever drift apart, phone and server-side reprocessing
        // would disagree, this catches it.
        val engine = PdrEngine()
        val steps = engine.run(SyntheticWalk.path(listOf(30 to 0.0), noise = 0.0))
        assertEquals(30, steps.size)
        assertEquals(20.24399480947982, engine.distanceM, 1e-9)
        assertEquals(0.656299, steps[0].lengthM, 1e-6)
    }
}
