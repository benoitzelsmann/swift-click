package org.swiftclick.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * English source strings shown in French, as swift_click/core/i18n.py: the same fr.json, plus the
 * sentences only Android shows. Exact sentences first, then sentences with {fields}, then each part
 * of a sentence joined by " · ", ": "…
 */
class I18n(vararg tables: String) {
    private val french: Map<String, String> = tables.fold(emptyMap()) { all, table ->
        all + (Json.parseToJsonElement(table) as JsonObject).mapValues { it.value.jsonPrimitive.content }
    }
    private class Pattern(val regex: Regex, val fields: List<String>, val target: String)

    private val field = Regex("\\{([^{}]*)\\}")
    // A specific sentence must win over a generic prefix such as "Version {version}".
    private val patterns = french.filterKeys { '{' in it }.entries
        .sortedByDescending { field.replace(it.key, "").length }
        .map { (source, target) ->
            val fields = field.findAll(source).map { it.groupValues[1] }.toList()
            val literals = source.split(field)
            val expression = literals.mapIndexed { i, literal -> Regex.escape(literal) + if (i < fields.size) "(.+?)" else "" }.joinToString("")
            Pattern(Regex(expression, RegexOption.DOT_MATCHES_ALL), fields, target)
        }

    /** French on; English otherwise. */
    @Volatile var enabled = false

    fun tr(text: String): String {
        if (!enabled || text.isEmpty()) return text
        french[text]?.let { return it }
        for (pattern in patterns) {
            val match = pattern.regex.matchEntire(text) ?: continue
            var result = pattern.target
            pattern.fields.forEachIndexed { i, name ->
                // A reason inside a sentence is a sentence too; a name is left as it is.
                val value = match.groupValues[i + 1]
                result = result.replace("{$name}", if (name == "error") tr(value) else value)
            }
            return result
        }
        for (separator in listOf("\n", " · ", " — ", ": ", " / ")) {
            if (separator in text) return text.split(separator).joinToString(separator) { tr(it) }
        }
        if (text.startsWith("› ") || text.startsWith("⌄ ")) return text.take(2) + tr(text.drop(2))
        return text
    }

    /** Fill {fields} of an English source, then translate the whole sentence. */
    fun tr(source: String, vararg values: Pair<String, Any?>): String =
        tr(values.fold(source) { text, (name, value) -> text.replace("{$name}", value.toString()) })
}
