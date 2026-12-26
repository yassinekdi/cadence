// The Android app. TinyASR and its models come from ~/cadence-models, never from git (D36)
plugins {
    id("com.android.application")
    kotlin("android")
}
kotlin { jvmToolchain(17) }

val tinyasr = "${System.getProperty("user.home")}/cadence-models"
val models = tasks.register<Sync>("models") {
    from("$tinyasr/tinyasr-models/models") { include("fr-de.tzf", "en-ru-uk.tzf", "silero_vad.onnx") }
    into(layout.buildDirectory.dir("models"))
}

android {
    namespace = "cadence.phone"
    compileSdk = 36
    ndkVersion = "28.2.13676358"
    defaultConfig {
        applicationId = "cadence.phone"
        minSdk = 33
        targetSdk = 36
        versionCode = 1
        versionName = "0"
        buildConfigField("boolean", "COLLECT", "true")   // false: nothing can be saved, and the switch is gone (D74)
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        externalNativeBuild { cmake { arguments += "-DTINYASR=$tinyasr/tinyasr-src" } }
    }
    buildFeatures { buildConfig = true }
    androidResources { noCompress += listOf("tzf", "onnx") }
    externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt") } }
    sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("models"))
}
tasks.named("preBuild") { dependsOn(models) }
dependencies {
    implementation(project(":rules"))
    testImplementation(kotlin("test-junit"))
}
