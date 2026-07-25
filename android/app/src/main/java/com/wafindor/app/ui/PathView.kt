package com.wafindor.app.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.util.AttributeSet
import android.view.View
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.sin

/**
 * Top-down view of the walked path, north up. Scales itself so the whole path
 * fits, with a 1 m grid (or 5 / 10 m once the path gets big).
 */
class PathView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
) : View(context, attrs) {

    private var points: List<Pair<Float, Float>> = emptyList()
    private var headingRad = 0f

    private val density = resources.displayMetrics.density
    private val gridPaint = Paint().apply { color = Color.parseColor("#1D2630"); strokeWidth = 1f }
    private val pathPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#3EC7A2")
        style = Paint.Style.STROKE
        strokeWidth = 3f * density
        strokeJoin = Paint.Join.ROUND
        strokeCap = Paint.Cap.ROUND
    }
    private val startPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#5AA9F0") }
    private val headPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#F2B950") }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#8593A3")
        textSize = 12f * density
    }
    private val path = Path()

    fun setData(points: List<Pair<Float, Float>>, headingDeg: Double) {
        this.points = points
        this.headingRad = Math.toRadians(headingDeg).toFloat()
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        canvas.drawColor(Color.parseColor("#0B0F14"))
        val w = width.toFloat()
        val h = height.toFloat()

        var minX = 0f; var maxX = 0f; var minY = 0f; var maxY = 0f
        for ((x, y) in points) {
            minX = minOf(minX, x); maxX = maxOf(maxX, x)
            minY = minOf(minY, y); maxY = maxOf(maxY, y)
        }
        val span = max(max(maxX - minX, maxY - minY), 10f) * 1.2f
        val scale = minOf(w, h) / span
        val cx = (minX + maxX) / 2
        val cy = (minY + maxY) / 2
        fun sx(x: Float) = w / 2 + (x - cx) * scale
        fun sy(y: Float) = h / 2 - (y - cy) * scale // north up

        val gridM = when {
            span > 150 -> 10f
            span > 40 -> 5f
            else -> 1f
        }
        var gx = kotlin.math.floor((cx - w / 2 / scale) / gridM) * gridM
        while (sx(gx) < w) { canvas.drawLine(sx(gx), 0f, sx(gx), h, gridPaint); gx += gridM }
        var gy = kotlin.math.floor((cy - h / 2 / scale) / gridM) * gridM
        while (sy(gy) > 0) { canvas.drawLine(0f, sy(gy), w, sy(gy), gridPaint); gy += gridM }
        canvas.drawText("grid ${gridM.toInt()} m  ·  N ↑", 8 * density, h - 8 * density, textPaint)

        if (points.isEmpty()) return
        path.reset()
        points.forEachIndexed { i, (x, y) ->
            if (i == 0) path.moveTo(sx(x), sy(y)) else path.lineTo(sx(x), sy(y))
        }
        canvas.drawPath(path, pathPaint)

        val (sx0, sy0) = points.first()
        canvas.drawCircle(sx(sx0), sy(sy0), 5 * density, startPaint)

        // current position with a small heading arrow
        val (lx, ly) = points.last()
        val px = sx(lx); val py = sy(ly)
        canvas.drawCircle(px, py, 6 * density, headPaint)
        val len = 18 * density
        canvas.drawLine(
            px, py,
            px + len * sin(headingRad), py - len * cos(headingRad),
            headPaint.apply { strokeWidth = 3 * density },
        )
    }
}
