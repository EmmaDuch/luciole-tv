plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Luciole pour Android TV : l'appli de la TV Samsung (dossier tv/ du dépôt) dans un WebView,
// avec le lecteur d'Android (Media3) à la place de celui de Samsung.
val lucioleVersion = (project.findProperty("lucioleVersion") as String?) ?: "1.1.0-dev"
val lucioleCode = ((project.findProperty("lucioleCode") as String?) ?: "1").toInt()

android {
    namespace = "io.github.emmaduch.luciole.tv"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.emmaduch.luciole.tv"
        minSdk = 24
        targetSdk = 35
        versionCode = lucioleCode
        versionName = lucioleVersion
    }

    // les pages de l'appli TV, telles quelles : file:///android_asset/index.html
    sourceSets {
        getByName("main") {
            assets.srcDirs(rootProject.file("../tv"))
        }
    }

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
    lint {
        abortOnError = false
        checkReleaseBuilds = false
    }
}

dependencies {
    implementation("androidx.media3:media3-exoplayer:1.4.1")
    implementation("androidx.media3:media3-exoplayer-hls:1.4.1")
    implementation("androidx.media3:media3-ui:1.4.1")
    implementation("androidx.media3:media3-extractor:1.4.1")
    implementation("androidx.media3:media3-datasource:1.4.1")
    implementation("androidx.annotation:annotation:1.9.1")
}
