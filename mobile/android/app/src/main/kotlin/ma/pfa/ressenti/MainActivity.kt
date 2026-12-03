package ma.pfa.ressenti

import android.content.Intent
import android.os.Build
import android.speech.SpeechRecognizer
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterFragmentActivity() {
    private var actions: MethodChannel? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        actions = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "ma.pfa.ressenti/actions")
        actions?.setMethodCallHandler { call, result ->
            when (call.method) {
                "takeMoodWidget" -> {
                    val tapped = intent.action == MoodWidget.action
                    if (tapped) intent.action = null
                    result.success(tapped)
                }
                "localSpeechAvailable" -> result.success(
                    Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                        SpeechRecognizer.isOnDeviceRecognitionAvailable(this)
                )
                else -> result.notImplemented()
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.action == MoodWidget.action) actions?.invokeMethod("moodWidget", null)
    }
}
