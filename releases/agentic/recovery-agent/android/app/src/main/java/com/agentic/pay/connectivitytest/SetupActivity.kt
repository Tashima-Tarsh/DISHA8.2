package com.agentic.pay.connectivitytest

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.view.WindowManager
import android.widget.*

/** Setup uses the existing device-key enrollment; carrier activation stays in system settings. */
class SetupActivity : Activity() {
    private lateinit var credentialStore: CredentialStore
    private lateinit var esimStatus: TextView
    private lateinit var esimButton: Button
    private lateinit var pairingStatus: TextView
    private lateinit var registerButton: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if (RootUtil.isRooted(this)) {
            setContentView(TextView(this).apply { text = "Rooted devices are not supported." })
            return
        }
        credentialStore = CredentialStore.init(this)
        DeviceConfig.init(this)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 32, 32, 32)
        }
        layout.addView(TextView(this).apply { text = "DISHA Receiver Setup"; textSize = 24f })
        esimStatus = TextView(this)
        layout.addView(esimStatus)
        esimButton = Button(this).apply {
            text = "Manage eSIM in Android"
            setOnClickListener { EsimSetup.openSettings(this@SetupActivity) }
        }
        layout.addView(esimButton)
        pairingStatus = TextView(this)
        layout.addView(pairingStatus)
        layout.addView(Button(this).apply {
            text = "Enroll with owner pairing code"
            setOnClickListener { startActivity(Intent(this@SetupActivity, PairingActivity::class.java)) }
        })
        registerButton = Button(this).apply {
            text = "Register receiving UPI"
            setOnClickListener { startActivity(Intent(this@SetupActivity, RegisterUpiActivity::class.java)) }
        }
        layout.addView(registerButton)
        layout.addView(Button(this).apply { text = "Back"; setOnClickListener { finish() } })
        setContentView(ScrollView(this).apply { addView(layout) })
    }

    override fun onResume() {
        super.onResume()
        if (!::esimStatus.isInitialized) return
        val state = EsimSetup.state(this)
        esimStatus.text = state.description
        esimButton.isEnabled = state == EsimSetup.State.AVAILABLE
        val enrolled = credentialStore.isEnrolled()
        pairingStatus.text = if (enrolled) "Device enrolled" else "Device not enrolled"
        registerButton.isEnabled = enrolled
    }
}
