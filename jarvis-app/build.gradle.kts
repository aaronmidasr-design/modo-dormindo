plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "br.dev.jarvis"
    compileSdk = 34

    defaultConfig {
        applicationId = "br.dev.jarvis"
        minSdk = 24
        targetSdk = 34
        versionCode = 7
        versionName = "3.3"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
