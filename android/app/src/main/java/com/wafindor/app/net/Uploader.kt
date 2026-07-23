package com.wafindor.app.net

import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.HttpException
import java.util.ArrayDeque

/**
 * Buffers data in memory and uploads it in batches about once a second.
 *
 * When a request fails (no network, server restarting...) the batch stays in
 * the buffer and we back off 1s, 2s, 4s ... up to 30s. Resending is safe because
 * the backend ignores rows it already has (unique keys + ON CONFLICT DO NOTHING).
 *
 * Readings are capped at [maxBufferedReadings]: if we're offline for a long
 * time we drop the oldest raw readings, but never steps or positions, those
 * are what the path is made of.
 */
class Uploader(
    private val api: WafindorApi,
    private val sessionId: Int,
    private val onStatus: (UploadStatus) -> Unit = {},
    private val maxBufferedReadings: Int = 300_000,
) {
    private val readings = ArrayDeque<ReadingIn>()
    private val steps = ArrayDeque<StepIn>()
    private val positions = ArrayDeque<PositionIn>()
    private val lock = Any()
    private var job: Job? = null
    private var sent = 0L
    private var dropped = 0L

    fun addReading(r: ReadingIn) = synchronized(lock) {
        readings.addLast(r)
        while (readings.size > maxBufferedReadings) {
            readings.removeFirst()
            dropped++
        }
    }

    fun addStep(step: StepIn, position: PositionIn) = synchronized(lock) {
        steps.addLast(step)
        positions.addLast(position)
    }

    fun addPosition(position: PositionIn) = synchronized(lock) { positions.addLast(position) }

    fun pending(): Int = synchronized(lock) { readings.size + steps.size + positions.size }

    fun start(scope: CoroutineScope) {
        job = scope.launch {
            var backoffMs = 1_000L
            while (isActive) {
                val ok = flushOnce()
                if (ok) {
                    backoffMs = 1_000L
                    delay(1_000L)
                } else {
                    delay(backoffMs)
                    backoffMs = (backoffMs * 2).coerceAtMost(30_000L)
                }
            }
        }
    }

    /** Try to upload everything that's left, used when the session stops. */
    suspend fun drain(maxAttempts: Int = 5): Boolean {
        // wait for an upload that's in flight, otherwise both would remove the same batch
        job?.cancelAndJoin()
        repeat(maxAttempts) { attempt ->
            while (pending() > 0) {
                if (!flushOnce()) break
            }
            if (pending() == 0) return true
            delay(1_000L * (attempt + 1))
        }
        return pending() == 0
    }

    /** One round of uploads. Returns false if something failed. */
    private suspend fun flushOnce(): Boolean {
        // positions/steps first: they're small and the dashboard map needs them
        return upload(positions, POSITION_BATCH) { api.uploadPositions(sessionId, PositionBatch(it)) } &&
            upload(steps, STEP_BATCH) { api.uploadSteps(sessionId, StepBatch(it)) } &&
            upload(readings, READING_BATCH) { api.uploadReadings(sessionId, ReadingBatch(it)) }
    }

    private suspend fun <T> upload(queue: ArrayDeque<T>, max: Int, send: suspend (List<T>) -> IngestResult): Boolean {
        val batch = synchronized(lock) { queue.take(max) }
        if (batch.isEmpty()) return true
        return try {
            send(batch)
            synchronized(lock) { repeat(batch.size) { queue.removeFirst() } }
            sent += batch.size
            report(error = null)
            true
        } catch (e: HttpException) {
            Log.w(TAG, "upload failed: HTTP ${e.code()}")
            if (e.code() in DROP_CODES) {
                // the server will never accept this batch (validation error,
                // stopped session), drop it instead of retrying forever.
                // 401/403/5xx are retried, those can get fixed.
                synchronized(lock) { repeat(batch.size) { queue.removeFirst() } }
                dropped += batch.size
            }
            report(error = "HTTP ${e.code()}")
            false
        } catch (e: Exception) {
            Log.w(TAG, "upload failed: ${e.message}")
            report(error = e.message ?: e.javaClass.simpleName)
            false
        }
    }

    private fun report(error: String?) = onStatus(UploadStatus(sent, pending(), dropped, error))

    companion object {
        private const val TAG = "Uploader"
        private const val READING_BATCH = 3_000
        private const val STEP_BATCH = 500
        private const val POSITION_BATCH = 500
        private val DROP_CODES = setOf(400, 409, 413, 422)
    }
}

data class UploadStatus(val sent: Long, val pending: Int, val dropped: Long, val lastError: String?)
