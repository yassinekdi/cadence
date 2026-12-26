// The v0 rules, with nothing Android-specific in them (D56)
plugins {
    kotlin("jvm")
}
kotlin { jvmToolchain(17) }
dependencies { testImplementation(kotlin("test")) }
tasks.test { useJUnitPlatform() }
