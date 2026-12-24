import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

// One version for every platform: the repository's VERSION file (4.3.0 → 40300).
val appVersion = rootDir.resolve("../VERSION").readText().trim()
val appVersionCode = appVersion.substringBefore('-').split('.').map(String::toInt)
    .let { (major, minor, patch) -> major * 10000 + minor * 100 + patch }

// Release signing key: from the environment (the release workflow's secrets) or from
// android/keystore.properties on a maintainer's computer (storeFile, storePassword, keyAlias,
// keyPassword). Neither is in the repository. Without a key the release APK stays unsigned.
val keystoreProperties = rootDir.resolve("keystore.properties").takeIf { it.isFile }
    ?.let { file -> Properties().apply { file.inputStream().use { load(it) } } }
fun signingValue(env: String, key: String): String? = System.getenv(env) ?: keystoreProperties?.getProperty(key)
val releaseKeystore = signingValue("SWIFT_CLICK_KEYSTORE", "storeFile")?.let(rootDir::resolve)

android {
    namespace = "org.swiftclick.android"
    compileSdk = 36

    defaultConfig {
        applicationId = "org.swiftclick.android"
        minSdk = 31
        targetSdk = 36
        versionCode = appVersionCode
        versionName = appVersion
    }

    signingConfigs {
        if (releaseKeystore != null) create("release") {
            storeFile = releaseKeystore
            storePassword = signingValue("SWIFT_CLICK_KEYSTORE_PASSWORD", "storePassword")
            keyAlias = signingValue("SWIFT_CLICK_KEY_ALIAS", "keyAlias")
            keyPassword = signingValue("SWIFT_CLICK_KEY_PASSWORD", "keyPassword")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    // The tests run without a phone: Android's own methods answer nothing there.
    testOptions { unitTests.isReturnDefaultValues = true }
    // French: the desktop's fr.json, plus app/src/main/assets/android-fr.json for Android's own sentences.
    sourceSets["main"].assets.srcDir(rootDir.resolve("../swift_click/resources/locales"))
    // The desktop's pictures (controllers, riding apps), copied so the APK carries only these.
    sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("generated/desktopImages"))
}

val desktopImages = tasks.register<Sync>("desktopImages") {
    from(rootDir.resolve("../swift_click/resources/assets")) {
        include("click-right.png", "click-v1.png", "di2-levers.png", "di2-levers-dark.png",
            "mywhoosh.png", "incyclist.png", "tpv.png", "app-mark.png")
    }
    into(layout.buildDirectory.dir("generated/desktopImages"))
}
tasks.named("preBuild") { dependsOn(desktopImages) }

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
    implementation(project(":core"))
    implementation(libs.coroutines.android)
    implementation(libs.jmdns)
    implementation(libs.core.ktx)
    implementation(libs.lifecycle.runtime)
    implementation(libs.lifecycle.compose)
    implementation(libs.activity.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    implementation(libs.compose.icons)
    implementation(libs.compose.tooling.preview)
    debugImplementation(libs.compose.tooling)
    testImplementation(libs.junit)
    testImplementation(libs.coroutines.test)
    testImplementation(libs.mockito)
}
