plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "tech.skyl3t.kmproof"
    compileSdk = 36

    defaultConfig {
        applicationId = "tech.skyl3t.kmproof"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "0.1-proof"
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    packaging {
        jniLibs {
            // Executables shipped as lib*.so must exist as real files in nativeLibraryDir.
            useLegacyPackaging = true
            pickFirsts += listOf("**/libc++_shared.so")
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.14"
        pip {
            install("numpy==2.6.0rc1")
            // 2.0.4's arm64/x86_64 Android wheels contain a macOS .so; 2.0.3 is the last good one.
            install("sherpa-onnx==2.0.3")
        }
    }
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
}
