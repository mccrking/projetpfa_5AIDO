package ma.pfa.ressenti

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews

class MoodWidget : AppWidgetProvider() {
    companion object {
        const val action = "ma.pfa.ressenti.LOG_MOOD_WIDGET"
    }

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        for (id in ids) {
            val intent = Intent(context, MainActivity::class.java).apply { action = MoodWidget.action }
            val open = PendingIntent.getActivity(
                context, id, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            val view = RemoteViews(context.packageName, R.layout.mood_widget)
            view.setOnClickPendingIntent(R.id.log_mood, open)
            manager.updateAppWidget(id, view)
        }
    }
}
