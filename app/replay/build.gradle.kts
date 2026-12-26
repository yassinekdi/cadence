// Lets eval/rules.py call the rules from the replay script (D62)
plugins {
    kotlin("jvm")
    application
}
kotlin { jvmToolchain(17) }
dependencies {
    implementation(project(":rules"))
    implementation("org.json:json:20240303")
}
application { mainClass = "cadence.replay.MainKt" }
