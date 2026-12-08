plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

// Version : le numéro de la publication (« 1.1.0-remix95 ») et un compteur qui ne fait que monter
val lucioleVersion = (project.findProperty("lucioleVersion") as String?) ?: "1.1.0-dev"
val lucioleCode = ((project.findProperty("lucioleCode") as String?) ?: "1").toInt()

android {
    namespace = "io.github.emmaduch.luciole"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.emmaduch.luciole"
        minSdk = 26
        targetSdk = 35
        versionCode = lucioleCode
        versionName = lucioleVersion
    }

    // Clé de signature : fournie par GitHub Actions (secrets), toujours la même pour que les mises à jour s'installent
    val ks = System.getenv("LUCIOLE_KEYSTORE")
    signingConfigs {
        if (ks != null && file(ks).exists()) {
            create("luciole") {
                storeFile = file(ks)
                storePassword = System.getenv("LUCIOLE_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("LUCIOLE_KEY_ALIAS") ?: "luciole"
                keyPassword = System.getenv("LUCIOLE_KEY_PASSWORD") ?: System.getenv("LUCIOLE_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("luciole") ?: signingConfigs.getByName("debug")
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
    lint {
        abortOnError = false
        checkReleaseBuilds = false
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.10.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.navigation:navigation-compose:2.8.4")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("io.coil-kt:coil-compose:2.7.0")
    implementation("androidx.media3:media3-exoplayer:1.4.1")
    implementation("androidx.media3:media3-exoplayer-hls:1.4.1")
    implementation("androidx.media3:media3-ui:1.4.1")
}
