package com.agentic.pay.connectivitytest

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.telephony.euicc.EuiccManager
import android.widget.Toast

/** Capability only: enabled eUICC does not prove a subscribed or connected carrier. */
object EsimSetup {
    enum class State(val description: String) {
        UNSUPPORTED("eSIM unavailable on this device"),
        DISABLED("eSIM management disabled or unavailable"),
        AVAILABLE("eSIM management available; carrier activation not verified"),
        UNKNOWN("eSIM capability could not be checked")
    }

    fun state(context: Context): State {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P ||
            !context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY_EUICC)) {
            return State.UNSUPPORTED
        }
        return try {
            val manager = context.getSystemService(EuiccManager::class.java)
            when {
                manager == null -> State.UNKNOWN
                manager.isEnabled -> State.AVAILABLE
                else -> State.DISABLED
            }
        } catch (_: RuntimeException) {
            State.UNKNOWN
        }
    }

    fun openSettings(activity: Activity) {
        if (state(activity) != State.AVAILABLE) {
            Toast.makeText(activity, "eSIM management is not available", Toast.LENGTH_LONG).show()
            return
        }
        try {
            activity.startActivity(Intent(EuiccManager.ACTION_MANAGE_EMBEDDED_SUBSCRIPTIONS))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(activity, "No system eSIM management app is installed", Toast.LENGTH_LONG).show()
        } catch (_: SecurityException) {
            Toast.makeText(activity, "System eSIM management access denied", Toast.LENGTH_LONG).show()
        }
    }
}
