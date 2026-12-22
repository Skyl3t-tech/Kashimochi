// The Android app (spec §2, §7, §9). Its Python is the shared app/ folder, copied into src/main/python by
// tools/prepare.py before each build (the workflow does it; so must a developer). The label, version and id come from
// Gradle properties the workflow reads from app/appname.py and app/version.py (build/names.py): no name is typed here.
plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

fun prop(name: String, default: String) = (project.findProperty(name) as String?)?.takeIf { it.isNotBlank() } ?: default

// V's own release key (later, from GitHub secrets: KEYSTORE_B64 and its passwords) makes the real app. Without it the
// build is a test build: the committed TEST key and the ".test" id, so it installs beside the real app, never over it.
val releaseStore = System.getenv("KM_KEYSTORE")?.let { file(it) }?.takeIf { it.exists() }

android {
    namespace = "tech.skyl3t.songstudy"
    compileSdk = 36

    defaultConfig {
        applicationId = prop("kmAppId", "tech.skyl3t.songstudy") // decision D1 (recommended id; never renamed)
        minSdk = 26 // Android 8: notification channels and foreground services without fallbacks
        targetSdk = 36
        versionCode = prop("kmVersionCode", "1").toInt()
        versionName = prop("kmVersionName", "2.0.0-beta.0")
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    signingConfigs {
        create("test") {
            storeFile = file("test-signing.keystore") // a throwaway TEST key, committed on purpose (proof-app notes)
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
        if (releaseStore != null) {
            create("own") {
                storeFile = releaseStore
                storePassword = System.getenv("KM_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("KM_KEY_ALIAS")
                keyPassword = System.getenv("KM_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        getByName("release") {
            isMinifyEnabled = false // Chaquopy's Java bridge finds classes by name
            if (releaseStore != null) {
                signingConfig = signingConfigs.getByName("own")
            } else {
                signingConfig = signingConfigs.getByName("test")
                applicationIdSuffix = ".test"
            }
        }
        getByName("debug") {
            signingConfig = signingConfigs.getByName("test")
            applicationIdSuffix = ".test"
        }
    }

    lint {
        checkReleaseBuilds = false // the beta builds in CI; lint runs by hand
    }

    packaging {
        jniLibs {
            // ffmpeg, ffprobe and QuickJS ship as lib*.so programs: they must be real files in nativeLibraryDir
            useLegacyPackaging = true
            pickFirsts += listOf("**/libc++_shared.so")
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.14"
        // Janome reads its dictionary files (sysdic/entries_*.py) as raw bytes through mmap: they must stay real .py
        // files on disk, not .pyc inside the APK (V, 22 Dec: Japanese songs failed with "a file is missing")
        extractPackages("janome.sysdic")
        pip {
            // every package is listed, with what it needs (genanki without PyYAML's compiled part): no surprises
            options("--no-deps")
            // numpy: PyPI's Android wheel (a release candidate; move to the final when out)
            install("numpy==2.6.0rc1")
            // sherpa-onnx 2.0.3 (2.0.4's Android wheels hold a macOS library), patched by tools/patch_sherpa.py so its
            // own onnxruntime (1.28.2) never shares a name with onnxruntime-android's (1.32.0) in the same process
            install(file("wheels/sherpa_onnx_core-2.0.3-py3-none-android_24_arm64_v8a.whl").absolutePath)
            install(file("wheels/sherpa_onnx-2.0.3-cp314-cp314-android_24_arm64_v8a.whl").absolutePath)
            // pure-Python packages (pinned in requirements.txt), and the ones PyPI has only as source, made into
            // wheels by the workflow (jieba; PyYAML's pure part for genanki)
            install("-r", file("requirements.txt").absolutePath)
            install(file("wheels/local").absolutePath + "/jieba-0.42.1-py3-none-any.whl")
            install(file("wheels/local").absolutePath + "/pyyaml_pure-6.0.2-py3-none-any.whl")
            // Kiwi's model (Korean words): the computer's kiwipiepy 0.25 uses the same one; the engine is libs/kiwi-android
            install(file("wheels/local").absolutePath + "/kiwipiepy_model-0.25.0-py3-none-any.whl")
        }
    }
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    implementation(files("libs/kiwi-android-v0.25.0.aar")) // the workflow downloads it (checked, tools/prepare.py kiwi)
}
