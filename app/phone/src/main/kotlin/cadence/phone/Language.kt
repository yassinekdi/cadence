package cadence.phone

import android.content.Context
import android.content.res.Configuration
import java.util.Locale

/** The language that Cadence listens to, chosen on the setup screen (D95). */
object Language {
    const val KEY = "language"
    fun settings(context: Context) = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    /** By default, the phone's language if Cadence knows it, otherwise English. */
    fun chosen(context: Context): String = settings(context).getString(KEY, null)
        ?: context.resources.configuration.locales[0].language.takeIf { it in Tiny.LANGUAGES } ?: "en"

    fun choose(context: Context, language: String) = settings(context).edit().putString(KEY, language).apply()

    /** To read the texts of the app in this language, whatever the phone's. */
    fun texts(context: Context, language: String = chosen(context)): Context =
        context.createConfigurationContext(Configuration(context.resources.configuration).apply { setLocale(Locale.forLanguageTag(language)) })
}
