pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        // Google's mirror of Maven Central, only for Robolectric's ~170 MB Android runtime jar
        // (Maven Central often rate-limits that download with HTTP 429).
        maven("https://maven-central.storage-download.googleapis.com/maven2") {
            content { includeModule("org.robolectric", "android-all-instrumented") }
        }
        mavenCentral()
    }
}

rootProject.name = "GitaChat"
include(":app")
