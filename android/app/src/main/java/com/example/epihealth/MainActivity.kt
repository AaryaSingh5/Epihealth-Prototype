package com.example.epihealth

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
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
    private lateinit var output: TextView

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        if (grants.values.any { it }) fetchZoneForCurrentLocation()
        else output.text = "Location permission denied. Enable it in app settings."
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        output = TextView(this).apply {
            textSize = 16f
            setPadding(0, 32, 0, 0)
        }
        val button = Button(this).apply {
            text = "Check my zone"
            setOnClickListener { requestAndCheck() }
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 120, 48, 48)
            addView(button, ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            addView(output)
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
        output.text = "Getting GPS fix..."
        fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, CancellationTokenSource().token)
            .addOnSuccessListener { loc ->
                if (loc == null) {
                    output.text = "No GPS fix. Set the emulator location and try again."
                } else {
                    output.text = "GPS: ${loc.latitude}, ${loc.longitude}\nChecking zone..."
                    scope.launch {
                        output.text = fetchZoneStatus(loc.latitude, loc.longitude)
                    }
                }
            }
            .addOnFailureListener { output.text = "GPS error: ${it.message}" }
    }

    private suspend fun fetchZoneStatus(lat: Double, lon: Double): String =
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
                    return@withContext "Backend error ($code): $detail"
                }

                val json = JSONObject(body)
                val status = json.getJSONObject("status")
                val recs = status.getJSONArray("recommendations")
                val notes = status.optJSONArray("notes")
                val errors = json.optJSONArray("errors")

                buildString {
                    appendLine("Zone status: ${status.getString("label")}")
                    val heatLevel = status.optString("heat_alert_level", "white")
                    if (heatLevel != "white" && heatLevel != "unknown" && heatLevel != "none") {
                        appendLine("Heat alert: ${heatLevel.uppercase()}")
                    }
                    json.optJSONObject("air")?.let { air ->
                        val aqiLabel = air.optString("aqi_label", json.optString("aqi_label", "indicative"))
                        appendLine(
                            "AQI ${air.getInt("aqi")} (${air.getString("category")}), " +
                                "${air.getInt("stations_used")} stations, $aqiLabel"
                        )
                    } ?: appendLine("Air quality: unavailable")
                    json.optJSONObject("weather")?.let { w ->
                        val temp = if (w.isNull("temp_c")) "N/A" else "${w.getDouble("temp_c")} °C"
                        val uv = if (w.isNull("uv_index")) "N/A" else w.getDouble("uv_index").toString()
                        appendLine("Temp $temp, UV $uv")
                    }
                    appendLine()
                    appendLine("Advice:")
                    for (i in 0 until recs.length()) appendLine("• ${recs.getString(i)}")
                    if (notes != null && notes.length() > 0) {
                        appendLine()
                        appendLine("Notes:")
                        for (i in 0 until notes.length()) appendLine("• ${notes.getString(i)}")
                    }
                    if (errors != null && errors.length() > 0) {
                        appendLine()
                        appendLine("Data issues:")
                        for (i in 0 until errors.length()) appendLine("• ${errors.getString(i)}")
                    }
                }
            } catch (e: Exception) {
                "Request failed: ${e.message}\n(Is the backend running on port 8000?)"
            } finally {
                conn?.disconnect()
            }
        }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}
