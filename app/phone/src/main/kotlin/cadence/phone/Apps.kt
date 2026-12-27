package cadence.phone

import android.content.*
import android.content.res.Configuration
import cadence.rules.App
import java.util.Locale

/** The installed apps, with their French and English names, because the user speaks both. */
class Apps(private val context: Context) {
    private var screens = emptyMap<String, ComponentName>()
    var list = emptyList<App>(); private set

    fun load() {
        val packages = context.packageManager
        val found = packages.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0).map { it.activityInfo }
            .filter { it.packageName != context.packageName }
        val names = mutableMapOf<String, ComponentName>()
        list = found.mapNotNull { info ->
            val name = info.loadLabel(packages).toString()
            if (names.putIfAbsent(name, ComponentName(info.packageName, info.name)) != null) return@mapNotNull null
            val others = Tiny.LANGUAGES.mapNotNull { language -> label(info.packageName, (info.labelRes.takeIf { it != 0 } ?: info.applicationInfo.labelRes), language) }
            val google = if (info.packageName.startsWith("com.google.") || info.packageName == "com.android.chrome") listOf("Google $name") else emptyList()
            App(name, (others + google + NICKNAMES[name].orEmpty()).distinct() - name)
        }
        screens = names
    }

    private fun label(app: String, id: Int, language: String): String? = if (id == 0) null else runCatching {
        val local = Configuration(context.resources.configuration).apply { setLocale(Locale(language)) }
        context.createPackageContext(app, 0).createConfigurationContext(local).getString(id)
    }.getOrNull()

    private companion object {
        /** Names that people still use. */
        val NICKNAMES = mapOf("BoursoBank" to listOf("Boursorama"), "Messages" to listOf("Messagerie"))
    }

    fun open(name: String) = context.startActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        .setComponent(screens[name]).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED))
}
