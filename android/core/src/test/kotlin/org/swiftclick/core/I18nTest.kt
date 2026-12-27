package org.swiftclick.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class I18nTest {
    private val desktop = File("../../swift_click/resources/locales/fr.json").readText()
    private val i18n = I18n(desktop, """{"Only on Android": "Seulement sur Android"}""").apply { enabled = true }
    /** With the sentences of the app, as the phone reads them. */
    private val android = I18n(desktop, File("../app/src/main/assets/android-fr.json").readText()).apply { enabled = true }

    @Test fun exactPatternedAndJoinedSentences() {
        assertEquals("Vitesse +", i18n.tr("Gear up"))
        assertEquals("Batterie 80 %", i18n.tr("Battery {percent}%", "percent" to 80))
        assertEquals("Vitesse + · Connecter", i18n.tr("Gear up · Connect"))
        assertEquals("Seulement sur Android", i18n.tr("Only on Android"))
        assertEquals("Le lien n’a pas démarré : Connecter", i18n.tr("The connection could not start: Connect"))
        assertEquals("Unknown text", i18n.tr("Unknown text"))
    }

    @Test fun englishIsUnchanged() {
        i18n.enabled = false
        assertEquals("Gear up", i18n.tr("Gear up"))
    }

    @Test fun lockedSettingsNameTheStopButton() {
        assertEquals("Arrêtez la séance pour modifier ces réglages.", android.tr("Stop the session to change these settings."))
    }

    @Test fun permissionsSayWhereToFindThem() {
        val nearby = android.tr("Swift Click needs the Nearby devices permission to find controllers. " +
            "If Android no longer asks, allow it in App info › Permissions.")
        assertTrue(nearby, "Infos sur l’appli › Autorisations" in nearby)
    }

    @Test fun capturesSayTheirFolder() {
        val both = "For screenshots (Pictures/Swift Click) and videos without sound (Movies/Swift Click)."
        for ((text, folder) in listOf("Recording saved in Movies/Swift Click" to "Movies", "Last 30 seconds saved in Movies/Swift Click" to "Movies",
            "Screenshot saved in Pictures/Swift Click" to "Pictures", both to "Movies", both to "Pictures")) {
            val french = android.tr(text)
            assertTrue(french, french != text && "$folder/Swift Click" in french)
        }
    }

    @Test fun theHintsBeforeTheFirstRideAreFrench() {
        for (text in listOf("Controller saved: tap Start riding to connect it.", "Recording started", "Allow screen video for this session first",
            "Captures work once the session has started and you have allowed the screen video. Android asks again at each session.")) {
            assertTrue(text, android.tr(text) != text)
        }
    }

    @Test fun theDrawingAndTheFirstErrorUseTheWordsOfThePages() {
        assertEquals("Palettes gauches", android.tr("Left paddles"))
        assertEquals("Palettes droites", android.tr("Right paddles"))
        assertEquals("Touchez le bouton du haut d’une cocotte, ou ses palettes.", android.tr("Tap a hood button or a lever's paddles."))
        assertEquals("Trouvez d’abord votre manette, sur la page Manette", android.tr("Find your controller first, on the Controller page"))
    }

    @Test fun eventsAreFrenchToTheEnd() {
        assertEquals("Di2 · Le Di2 s’est déconnecté pendant la connexion · nouvelle tentative",
            android.tr("Di2 · The Di2 disconnected during the login · retrying"))
        assertEquals("Sortie du maintien non confirmée · Le Bluetooth est désactivé",
            android.tr("OAD exit not confirmed · Bluetooth is off"))
        assertEquals("Contrôle du maintien indisponible · Android n’a pas répondu à temps",
            android.tr("OAD check unavailable · Android did not answer in time"))
        assertEquals("Renouvellement du maintien échoué · reconnexion préventive à la place · Android n’a pas répondu à temps",
            android.tr("Keep-awake renewal failed · preventive reconnection instead · Android did not answer in time"))
    }
}
