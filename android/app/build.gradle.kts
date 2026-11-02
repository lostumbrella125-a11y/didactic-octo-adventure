import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.roborazzi)
}

// ---- Release signing (upload key). Never committed: values come from android/keystore.properties
// (gitignored) or environment variables. Without them the release build is left unsigned.
val keystoreProps = Properties().apply {
    val f = rootProject.file("keystore.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
fun signingValue(key: String, env: String): String? =
    keystoreProps.getProperty(key)?.takeIf { it.isNotBlank() } ?: System.getenv(env)?.takeIf { it.isNotBlank() }

val uploadStoreFile = signingValue("storeFile", "GITA_UPLOAD_STORE_FILE")
val uploadStorePassword = signingValue("storePassword", "GITA_UPLOAD_STORE_PASSWORD")
val uploadKeyAlias = signingValue("keyAlias", "GITA_UPLOAD_KEY_ALIAS")
val uploadKeyPassword = signingValue("keyPassword", "GITA_UPLOAD_KEY_PASSWORD")
val hasUploadKey = listOf(uploadStoreFile, uploadStorePassword, uploadKeyAlias, uploadKeyPassword).all { it != null } &&
    file(uploadStoreFile!!).exists()

// ---- Server URL: one build setting, `gitaServerUrl`. Taken from the first of
//   ./gradlew assembleDebug -PgitaServerUrl=https://your.domain
//   android/local.properties (gitignored):   gitaServerUrl=https://your.domain
//   environment variable:                    GITA_SERVER_URL=https://your.domain
// When it is unset the app uses app/src/main/assets/config.json exactly as before.
val localProps = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
val gitaServerUrl: String = listOf(
    project.findProperty("gitaServerUrl") as String?,
    localProps.getProperty("gitaServerUrl"),
    System.getenv("GITA_SERVER_URL"),
).firstOrNull { !it.isNullOrBlank() }?.trim()?.trimEnd('/').orEmpty()
if (gitaServerUrl.isNotEmpty() && !Regex("^https?://[^/\\s]+(/\\S*)?$").matches(gitaServerUrl)) {
    throw GradleException("gitaServerUrl must look like https://your.domain (got \"$gitaServerUrl\")")
}

android {
    namespace = "app.gita.chat"
    compileSdk = 35

    defaultConfig {
        applicationId = "app.gita.chat"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
        // Empty = not set: AppConfig falls back to assets/config.json.
        buildConfigField("String", "SERVER_URL", "\"$gitaServerUrl\"")
    }

    signingConfigs {
        if (hasUploadKey) {
            create("upload") {
                storeFile = file(uploadStoreFile!!)
                storePassword = uploadStorePassword
                keyAlias = uploadKeyAlias
                keyPassword = uploadKeyPassword
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = if (hasUploadKey) signingConfigs.getByName("upload") else null
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }

    bundle {
        // The UI language follows the profile, not the device locale, so every language's
        // strings must ship to every user (Play would otherwise split them by device locale).
        language { enableSplit = false }
    }

    lint {
        // Every UI string must exist in all 9 languages.
        error += setOf("MissingTranslation", "ExtraTranslation")
        abortOnError = true
        checkReleaseBuilds = true
    }

    testOptions {
        unitTests {
            isIncludeAndroidResources = true
            all {
                it.maxHeapSize = "2g"
                // Contract tests: -PcontractBaseUrl=http://host:8000 runs them against a real
                // backend instead of starting android/mock-server/mock_server.py.
                it.systemProperty("contract.baseUrl", (project.findProperty("contractBaseUrl") as String?) ?: "")
                it.systemProperty("mock.server.dir", rootProject.file("mock-server").absolutePath)
                it.systemProperty("contract.examples.dir", rootProject.file("../docs/schemas/examples").absolutePath)
                it.inputs.dir(rootProject.file("mock-server"))
                it.inputs.dir(rootProject.file("../docs/schemas/examples"))
                if (project.hasProperty("contractBaseUrl")) it.outputs.upToDateWhen { false }
            }
        }
    }
}

roborazzi {
    outputDir.set(file("src/test/screenshots"))
}

// Robolectric's Android runtime jar, resolved by Gradle (cached, retried) instead of being
// downloaded by Robolectric itself at test time; tests then run Robolectric offline.
// The version is the one Robolectric (libs.versions.toml) uses for SDK 35.
val robolectricRuntime: Configuration by configurations.creating { isTransitive = false }
val robolectricJarsDir = layout.buildDirectory.dir("robolectric-jars")
val copyRobolectricJars = tasks.register<Copy>("copyRobolectricJars") {
    from(robolectricRuntime)
    into(robolectricJarsDir)
}
tasks.withType<Test>().configureEach {
    dependsOn(copyRobolectricJars)
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", robolectricJarsDir.get().asFile.absolutePath)
}

gradle.taskGraph.whenReady {
    if (gitaServerUrl.isNotEmpty()) {
        logger.lifecycle("gitaServerUrl: the app will talk to $gitaServerUrl")
        if (!gitaServerUrl.startsWith("https://") && allTasks.any { it.name.contains("Release") }) {
            throw GradleException("Release builds need an https:// gitaServerUrl (cleartext is blocked in release).")
        }
    }
    if (allTasks.any { it.name.contains("Release") && (it.name.startsWith("bundle") || it.name.startsWith("assemble")) } && !hasUploadKey) {
        logger.warn(
            "\nWARNING: no upload key configured -> the release build is UNSIGNED and cannot be uploaded to Play.\n" +
                "Create android/keystore.properties (storeFile, storePassword, keyAlias, keyPassword) or set\n" +
                "GITA_UPLOAD_STORE_FILE / GITA_UPLOAD_STORE_PASSWORD / GITA_UPLOAD_KEY_ALIAS / GITA_UPLOAD_KEY_PASSWORD.\n" +
                "See android/README.md.\n"
        )
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.datastore.preferences)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.foundation)
    implementation(libs.compose.material3)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.android)
    debugImplementation(libs.compose.ui.tooling)
    debugImplementation(libs.compose.ui.test.manifest)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.robolectric)
    testImplementation(libs.roborazzi)
    testImplementation(libs.roborazzi.compose)
    testImplementation(libs.roborazzi.junit.rule)
    testImplementation(libs.androidx.test.core)
    testImplementation(libs.androidx.test.ext.junit)
    testImplementation(platform(libs.compose.bom))
    testImplementation(libs.compose.ui.test.junit4)
    robolectricRuntime("org.robolectric:android-all-instrumented:15-robolectric-12650502-i7")
}
