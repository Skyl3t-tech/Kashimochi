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
        versionCode = 4
        versionName = "0.4-proof"
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    // One fixed throwaway test key, so each proof build installs over the last one.
    signingConfigs {
        getByName("debug") {
            storeFile = file("proof-debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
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
            // CI (tools/patch_sherpa.py) renames sherpa's bundled ORT 1.28.2 to libonnxrt_sher.so
            // (SONAME + NEEDED) and moves it to chaquopy/lib/, so it never collides with
            // onnxruntime-android's libonnxruntime.so (1.32.0) in the same process.
            install(file("wheels/sherpa_onnx_core-2.0.3-py3-none-android_24_arm64_v8a.whl").absolutePath)
            install(file("wheels/sherpa_onnx-2.0.3-cp314-cp314-android_24_arm64_v8a.whl").absolutePath)
        }
    }
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
}
