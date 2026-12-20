package com.example.epihealth

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class MainActivity : AppCompatActivity() {

    // Use 10.0.2.2 on an Android emulator without adb reverse.
    // With a physical device or emulator + `adb reverse tcp:8000 tcp:8000`, keep 127.0.0.1.
    private val backendUrl = "http://127.0.0.1:8000"

    private val fused by lazy { LocationServices.getFusedLocationProviderClient(this) }
    private val scope = CoroutineScope(Dispatchers.Main + SupervisorJob())

    private lateinit var headline: TextView
    private lateinit var statusLine: TextView
    private lateinit var details: TextView
    private lateinit var advice: TextView
    private lateinit var notes: TextView

    private data class ZoneView(
        val headline: String,
        val headlineColor: Int,
        val statusLine: String,
        val details: String,
        val advice: String,
        val notes: String,
    )

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        if (grants.values.any { it }) fetchZoneForCurrentLocation()
        else showMessage("Location permission denied. Enable it in app settings.")
    }

    private fun lp(top: Int): LinearLayout.LayoutParams =
        LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
            topMargin = top
        }

    private fun showMessage(msg: String) {
        headline.text = msg
        headline.setTextColor(0xFF000000.toInt())
        statusLine.text = ""
        details.text = ""
        advice.text = ""
        notes.text = ""
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val density = resources.displayMetrics.density
        val pad = (16 * density).toInt()
        val gapSmall = (4 * density).toInt()
        val gapMedium = (12 * density).toInt()
        val gapLarge = (16 * density).toInt()

        val button = Button(this).apply {
            text = "Check my zone"
            isAllCaps = false
            setOnClickListener { requestAndCheck() }
        }
        headline = TextView(this).apply {
            textSize = 26f
            setTypeface(null, Typeface.BOLD)
        }
        statusLine = TextView(this).apply {
            textSize = 14f
            setTextColor(0xFF616161.toInt())
        }
        details = TextView(this).apply {
            textSize = 16f
            setLineSpacing(0f, 1.2f)
        }
        advice = TextView(this).apply {
            textSize = 15f
            setLineSpacing(0f, 1.2f)
        }
        notes = TextView(this).apply {
            textSize = 13f
            setTextColor(0xFF757575.toInt())
        }

        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            addView(button, lp(0))
            addView(headline, lp(gapLarge))
            addView(statusLine, lp(gapSmall))
            addView(details, lp(gapMedium))
            addView(advice, lp(gapLarge))
            addView(notes, lp(gapMedium))
        }

        setContentView(ScrollView(this).apply {
            addView(
                container,
                ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
            )
        })
    }

    private fun requestAndCheck() {
        val hasFine = ContextCompat.checkSelfPermission(
            this, Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        val hasCoarse = ContextCompat.checkSelfPermission(
            this, Manifest.permission.ACCESS_COARSE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED

        if (hasFine || hasCoarse) fetchZoneForCurrentLocation()
        else permissionLauncher.launch(
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        )
    }

    @SuppressLint("MissingPermission")
    private fun fetchZoneForCurrentLocation() {
        showMessage("Getting GPS fix...")
        fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, CancellationTokenSource().token)
            .addOnSuccessListener { loc ->
                if (loc == null) {
                    showMessage("No GPS fix. Set the emulator location and try again.")
                } else {
                    showMessage("GPS: ${loc.latitude}, ${loc.longitude}\nChecking zone...")
                    scope.launch {
                        val view = fetchZoneStatus(loc.latitude, loc.longitude)
                        headline.text = view.headline
                        headline.setTextColor(view.headlineColor)
                        statusLine.text = view.statusLine
                        details.text = view.details
                        advice.text = view.advice
                        notes.text = view.notes
                    }
                }
            }
            .addOnFailureListener { showMessage("GPS error: ${it.message}") }
    }

    private suspend fun fetchZoneStatus(lat: Double, lon: Double): ZoneView =
        withContext(Dispatchers.IO) {
            var conn: HttpURLConnection? = null
            try {
                conn = (URL("$backendUrl/zone-status?lat=$lat&lon=$lon")
                    .openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15_000
                    readTimeout = 60_000
                }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()

                if (code !in 200..299) {
                    val detail = try {
                        JSONObject(body).opt("detail")?.toString() ?: body
                    } catch (_: Exception) {
                        body
                    }
                    return@withContext ZoneView(
                        headline = "Backend error ($code)",
                        headlineColor = 0xFFC62828.toInt(),
                        statusLine = "",
                        details = detail,
                        advice = "",
                        notes = "Check that the backend is running on port 8000 and that adb reverse is set up."
                    )
                }

                val json = JSONObject(body)
                val status = json.getJSONObject("status")
                val label = status.getString("label")
                val headlineColor = when (label) {
                    "Safe" -> 0xFF2E7D32.toInt()
                    "Caution" -> 0xFFEF6C00.toInt()
                    else -> 0xFFC62828.toInt()
                }

                val detailsText = buildString {
                    json.optJSONObject("air")?.let { air ->
                        appendLine("AQI ${air.getInt("aqi")} · ${air.getString("category")}")
                        appendLine("${air.getInt("stations_used")} stations · indicative PM-based value")
                    } ?: appendLine("Air quality: unavailable")
                    json.optJSONObject("weather")?.let { w ->
                        val temp = if (w.isNull("temp_c")) "N/A" else "${w.getDouble("temp_c")} °C"
                        appendLine("Temperature $temp")
                        val heatColor = status.optString("heat_alert_level", "unknown").ifBlank { "unknown" }
                        appendLine("Heat colour $heatColor")
                    }
                }.trimEnd()

                val recs = status.getJSONArray("recommendations")
                val adviceText = buildString {
                    append("What to do")
                    for (i in 0 until recs.length()) {
                        append("\n•  ")
                        append(recs.getString(i))
                    }
                }

                val notesArr = status.optJSONArray("notes")
                val notesText = if (notesArr != null && notesArr.length() > 0) {
                    (0 until notesArr.length()).joinToString("\n") { notesArr.getString(it) }
                } else {
                    ""
                }

                ZoneView(
                    headline = label,
                    headlineColor = headlineColor,
                    statusLine = "Ahmedabad · checked just now",
                    details = detailsText,
                    advice = adviceText,
                    notes = notesText
                )
            } catch (e: Exception) {
                ZoneView(
                    headline = "Request failed",
                    headlineColor = 0xFFC62828.toInt(),
                    statusLine = "",
                    details = e.message ?: "Unknown error",
                    advice = "",
                    notes = "Check that the backend is running on port 8000 and that adb reverse is set up."
                )
            } finally {
                conn?.disconnect()
            }
        }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}
