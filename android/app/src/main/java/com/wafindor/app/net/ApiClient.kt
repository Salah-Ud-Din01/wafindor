package com.wafindor.app.net

import com.wafindor.app.BuildConfig
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path
import java.util.concurrent.TimeUnit

interface WafindorApi {
    @GET("devices/me")
    suspend fun me(): DeviceOut

    @POST("sessions")
    suspend fun startSession(@Body body: SessionCreate): SessionOut

    @PATCH("sessions/{id}/stop")
    suspend fun stopSession(@Path("id") id: Int): SessionOut

    @POST("sessions/{id}/readings")
    suspend fun uploadReadings(@Path("id") id: Int, @Body body: ReadingBatch): IngestResult

    @POST("sessions/{id}/steps")
    suspend fun uploadSteps(@Path("id") id: Int, @Body body: StepBatch): IngestResult

    @POST("sessions/{id}/positions")
    suspend fun uploadPositions(@Path("id") id: Int, @Body body: PositionBatch): IngestResult
}

object ApiClient {
    /**
     * [baseUrl] like "https://wafindor.example.com/api" or "http://10.0.2.2:8000"
     * (the emulator's address for the computer it runs on).
     */
    fun create(baseUrl: String, apiKey: String): WafindorApi {
        val http = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                chain.proceed(chain.request().newBuilder().header("X-API-Key", apiKey).build())
            }
            .apply {
                if (BuildConfig.DEBUG) {
                    addInterceptor(HttpLoggingInterceptor().setLevel(HttpLoggingInterceptor.Level.BASIC))
                }
            }
            .build()

        return Retrofit.Builder()
            .baseUrl(normalize(baseUrl))
            .client(http)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(WafindorApi::class.java)
    }

    /** Retrofit wants exactly one trailing slash. */
    fun normalize(url: String): String = url.trim().trimEnd('/') + "/"
}
