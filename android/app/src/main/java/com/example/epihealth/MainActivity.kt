package com.example.epihealth

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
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
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

class MainActivity : AppCompatActivity() {

    // Emulator reaches the PC through: adb reverse tcp:8000 tcp:8000
    private val backendUrl = "http://127.0.0.1:8000"

    private val fused by lazy { LocationServices.getFusedLocationProviderClient(this) }
    private val scope = CoroutineScope(Dispatchers.Main + SupervisorJob())

    private val colorSafe = 0xFF2E7D32.toInt()
    private val colorCaution = 0xFFEF6C00.toInt()
    private val colorAvoid = 0xFFC62828.toInt()
    private val colorText = 0xFF212121.toInt()
    private val colorMuted = 0xFF757575.toInt()

    private val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
    private val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT

    private data class Zone(
        val headline: String,
        val color: Int,
        val subline: String,
        val meaning: String,
        val details: String,
        val advice: String,
        val notes: String
    )

    private lateinit var headline: TextView
    private lateinit var subline: TextView
    private lateinit var meaning: TextView
    private lateinit var details: TextView
    private lateinit var advice: TextView
    private lateinit var notes: TextView

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        if (grants.values.any { it }) fetchZone()
        else showZone(
            Zone(
                headline = "Location permission denied",
                color = colorAvoid,
                subline = "",
                meaning = "",
                details = "",
                advice = "",
                notes = "Allow location for this app in Android settings."
            )
        )
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = dp(20)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            setBackgroundColor(0xFFF4F6F8.toInt())
        }

        root.addView(tv(12f, colorMuted, bold = true).apply { text = "EPIHEALTH" })

        val button = Button(this).apply {
            text = "Check my zone"
            isAllCaps = false
            textSize = 16f
            setTextColor(Color.WHITE)
            background = rounded(0xFF1565C0.toInt(), dp(12))
            setOnClickListener { requestAndCheck() }
        }
        root.addView(button, lp(MATCH, dp(52), top = dp(12)))

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(18), dp(18), dp(18))
            background = rounded(Color.WHITE, dp(14))
        }
        headline = tv(28f, colorText, bold = true)
        subline = tv(14f, colorMuted, bold = false)
        meaning = tv(15f, colorText, bold = false)
        details = tv(16f, colorText, bold = false)
        card.addView(headline)
        card.addView(subline, lp(WRAP, WRAP, top = dp(2)))
        card.addView(meaning, lp(WRAP, WRAP, top = dp(10)))
        card.addView(details, lp(WRAP, WRAP, top = dp(12)))
        root.addView(card, lp(MATCH, WRAP, top = dp(16)))

        advice = tv(15f, colorText, bold = false)
        root.addView(advice, lp(MATCH, WRAP, top = dp(16)))

        notes = tv(13f, colorMuted, bold = false)
        root.addView(notes, lp(MATCH, WRAP, top = dp(12)))

        setContentView(ScrollView(this).apply { addView(root) })
        showZone(
            Zone(
                headline = "Ready",
                color = colorText,
                subline = "",
                meaning = "Tap the button to check the air and heat where you are.",
                details = "",
                advice = "",
                notes = ""
            )
        )
    }

    private fun requestAndCheck() {
        val ok = ContextCompat.checkSelfPermission(
            this, Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        if (ok) fetchZone()
        else permissionLauncher.launch(
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        )
    }

    @SuppressLint("MissingPermission")
    private fun fetchZone() {
        showZone(Zone("Finding your location…", colorText, "", "", "", "", ""))
        fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, CancellationTokenSource().token)
            .addOnSuccessListener { loc ->
                if (loc == null) {
                    showZone(
                        Zone(
                            headline = "No GPS fix",
                            color = colorAvoid,
                            subline = "",
                            meaning = "",
                            details = "",
                            advice = "",
                            notes = "Set the emulator location (⋮ → Location) and try again."
                        )
                    )
                } else {
                    showZone(Zone("Checking zone…", colorText, "", "", "", "", ""))
                    scope.launch {
                        showZone(fetchZoneStatus(loc.latitude, loc.longitude))
                    }
                }
            }
            .addOnFailureListener {
                showZone(
                    Zone("GPS error", colorAvoid, "", "", "", "", it.message ?: "")
                )
            }
    }

    private fun showZone(z: Zone) {
        headline.text = z.headline
        headline.setTextColor(z.color)
        subline.text = z.subline
        meaning.text = z.meaning
        details.text = z.details
        advice.text = z.advice
        notes.text = z.notes
    }

    private suspend fun fetchZoneStatus(lat: Double, lon: Double): Zone =
        withContext(Dispatchers.IO) {
            try {
                val conn = URL("$backendUrl/zone-status?lat=$lat&lon=$lon")
                    .openConnection() as HttpURLConnection
                conn.connectTimeout = 15_000
                conn.readTimeout = 60_000
                val json = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })

                val status = json.getJSONObject("status")
                val label = status.getString("label")
                val zoneColor = when (label) {
                    "Safe" -> colorSafe
                    "Caution" -> colorCaution
                    else -> colorAvoid
                }

                val air = json.optJSONObject("air")
                // Overall AQI is shown only when the backend returns one (three or more pollutants).
                val hasOverall = air != null && !air.isNull("aqi")

                val headlineText = if (hasOverall) label else "Indicative PM-based assessment"
                val headlineColor = if (hasOverall) zoneColor else colorMuted
                val meaningText = if (hasOverall)
                    meaningFor(label)
                else
                    "Overall AQI is not calculated because fewer than three pollutants are available. Sub-indices are shown below."

                val istZone = ZoneId.of("Asia/Kolkata")
                val istFormatter = DateTimeFormatter.ofPattern("d MMM, HH:mm", Locale.ENGLISH)

                fun formatIst(rawUtc: String): String =
                    try {
                        "${istFormatter.format(Instant.parse(rawUtc).atZone(istZone))} IST"
                    } catch (_: Exception) {
                        rawUtc
                    }

                val details = buildString {
                    if (air == null) {
                        appendLine("Air: unavailable")
                    } else if (hasOverall) {
                        appendLine("AQI (CPCB method): ${air.getString("category")} (${air.getInt("aqi")})")
                        appendLine("24-hour averages")
                        appendLine("${air.getInt("stations_used")} stations")
                    } else {
                        appendLine("Indicative PM-based assessment")
                        air.optJSONObject("sub_indices")?.let { subs ->
                            appendLine("Sub-indices:")
                            subs.keys().asSequence().toList().sorted().forEach { k ->
                                appendLine("${pollutantName(k)} sub-index: ${subs.getInt(k)}")
                            }
                        }
                        appendLine("${air.optInt("stations_used", 0)} stations")
                    }

                    if (air != null) {
                        val newestRaw = air.optString("newest_valid_reading_utc", "")
                        if (newestRaw.isNotBlank()) {
                            appendLine("Data up to ${formatIst(newestRaw)}")
                        }
                        val oldestRaw = air.optString("oldest_valid_reading_utc", "")
                        if (newestRaw.isNotBlank() && oldestRaw.isNotBlank()) {
                            try {
                                val diffMin = Duration.between(
                                    Instant.parse(oldestRaw),
                                    Instant.parse(newestRaw)
                                ).abs().toMinutes()
                                if (diffMin > 60) {
                                    appendLine("Stations report at different times, between ${formatIst(oldestRaw)} and ${formatIst(newestRaw)}.")
                                }
                            } catch (_: Exception) {
                                // Omit the spread note if the timestamps cannot be compared
                            }
                        }
                    }

                    json.optJSONObject("weather")?.let { w ->
                        appendLine("Temperature: ${w.getDouble("temp_c")} °C")
                    }
                    appendLine("Heat: ${heatLabel(status.optString("heat_alert_level"))}")
                }.trim()

                val recs = status.getJSONArray("recommendations")
                val advice = buildString {
                    for (i in 0 until recs.length()) appendLine("• ${recs.getString(i)}")
                }.trim()

                val notesArr = status.optJSONArray("notes")
                val notes = if (notesArr == null) "" else buildString {
                    for (i in 0 until notesArr.length()) appendLine(notesArr.getString(i))
                }.trim()

                Zone(
                    headline = headlineText,
                    color = headlineColor,
                    subline = placeLabel(json.optString("city"), lat, lon),
                    meaning = meaningText,
                    details = details,
                    advice = advice,
                    notes = notes
                )
            } catch (e: Exception) {
                Zone(
                    headline = "Could not reach the backend",
                    color = colorAvoid,
                    subline = "",
                    meaning = "",
                    details = "Technical: ${e.message}",
                    advice = "",
                    notes = "Fix: make sure uvicorn is running, then run\nadb reverse tcp:8000 tcp:8000\nand tap again."
                )
            }
        }

    private fun pollutantName(code: String): String = when (code) {
        "pm25" -> "PM2.5"
        "pm10" -> "PM10"
        "no2" -> "NO₂"
        "so2" -> "SO₂"
        "o3" -> "O₃"
        "co" -> "CO"
        "nh3" -> "NH₃"
        "pb" -> "Pb"
        else -> code.uppercase()
    }

    private fun meaningFor(label: String): String = when (label) {
        "Safe" -> "Normal outdoor activity is fine."
        "Caution" -> "People with asthma or heart disease, children and older adults should reduce long or heavy outdoor activity."
        else -> "Everyone should avoid heavy outdoor activity. Sensitive people should stay indoors."
    }

    private fun placeLabel(city: String?, lat: Double, lon: Double): String {
        val coords = "%.4f, %.4f".format(lat, lon)
        return if (city.isNullOrBlank() || city == "custom") {
            "Ahmedabad area · $coords"
        } else {
            "${city.replaceFirstChar { it.uppercase() }} · $coords"
        }
    }

    private fun heatLabel(colour: String?): String = when (colour) {
        "white" -> "no heat alert"
        "yellow" -> "hot day advisory"
        "orange" -> "heat alert day"
        "red" -> "extreme heat alert day"
        else -> "unknown"
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    private fun tv(size: Float, color: Int, bold: Boolean): TextView = TextView(this).apply {
        textSize = size
        setTextColor(color)
        if (bold) setTypeface(typeface, Typeface.BOLD)
        setLineSpacing(0f, 1.15f)
    }

    private fun lp(w: Int, h: Int, top: Int = 0): LinearLayout.LayoutParams =
        LinearLayout.LayoutParams(w, h).apply { topMargin = top }

    private fun rounded(color: Int, radius: Int): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = radius.toFloat()
        }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}