import java.net.URI
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

// Every build gets a distinct, monotonically useful version. Releases can pin
// both values with -PversionCode and -PversionName.
fun gitOutput(vararg args: String): String = try {
    providers.exec {
        commandLine("git", *args)
        workingDir(rootProject.projectDir.parentFile)
    }.standardOutput.asText.get().trim()
} catch (error: Exception) {
    ""
}

val gitCount = gitOutput("rev-list", "--count", "HEAD").toIntOrNull() ?: 0
val gitSha = gitOutput("rev-parse", "--short", "HEAD").ifEmpty { "unknown" }
val buildStamp = SimpleDateFormat("yyyyMMddHHmmss", Locale.US).format(Date())
val versionCodeOverride = providers.gradleProperty("versionCode").orNull?.toIntOrNull()
val versionNameOverride = providers.gradleProperty("versionName").orNull
val emulatorFixture = providers.gradleProperty("emulatorFixture").orNull == "true"
val usbFixture = providers.gradleProperty("usbFixture").orNull == "true"
val asrPackages = layout.projectDirectory.dir("asr")
val sherpaAar = asrPackages.file("sherpa-onnx-2.0.3.aar")
val asrAbi = providers.gradleProperty("asrAbi").getOrElse(
    if (emulatorFixture) "x86_64" else "arm64-v8a"
)
require(asrAbi in setOf("arm64-v8a", "armeabi-v7a", "x86_64", "x86")) {
    "Unsupported asrAbi: $asrAbi"
}

android {
    namespace = "xyz.hunaochufang.awesomeinterview"
    compileSdk = 36

    buildFeatures { buildConfig = true; compose = true }
    sourceSets.getByName("main").assets.srcDir(asrPackages.dir("assets"))
    packaging.jniLibs.excludes.addAll(setOf(
        "**/libsherpa-onnx-c-api.so",
        "**/libsherpa-onnx-cxx-api.so",
    ))
    sourceSets.getByName("debug").assets.srcDir("../../tests/fixtures")
    buildTypes.getByName("debug") {
        if (emulatorFixture || usbFixture) {
            applicationIdSuffix = ".acceptance"
            val fixtureHost = if (usbFixture) "127.0.0.1" else "10.0.2.2"
            buildConfigField("String", "SERVER_ORIGIN", "\"http://$fixtureHost:8878\"")
            buildConfigField("String", "ANDROID_UPDATE_FEED", "\"http://$fixtureHost:8878/android/\"")
            if (providers.gradleProperty("mockPersonalGlm").orNull == "true") {
                buildConfigField("String", "PERSONAL_GLM_URL", "\"http://$fixtureHost:8879/chat/completions\"")
            }
            if (providers.gradleProperty("mockPersonalAsr").orNull == "true") {
                buildConfigField("String", "PERSONAL_ASR_URL", "\"http://$fixtureHost:8879/audio/transcriptions\"")
            }
        }
    }

    defaultConfig {
        applicationId = "xyz.hunaochufang.awesomeinterview"
        minSdk = 26
        targetSdk = 36
        ndk.abiFilters.add(asrAbi)
        versionCode = versionCodeOverride ?: (1000 + gitCount)
        versionName = versionNameOverride ?: "1.4.0-alpha4.$gitCount-$gitSha.$buildStamp"
        buildConfigField("String", "BUILD_SHA", "\"$gitSha\"")
        buildConfigField("String", "BUILD_STAMP", "\"$buildStamp\"")
        buildConfigField("String", "ANDROID_UPDATE_FEED", "\"https://cfr2.hunaochufang.xyz/android/\"")
        buildConfigField("String", "ANDROID_UPDATE_ABI", "\"$asrAbi\"")
        buildConfigField("String", "PERSONAL_GLM_URL", "\"https://open.bigmodel.cn/api/paas/v4/chat/completions\"")
        buildConfigField("String", "PERSONAL_ASR_URL", "\"https://open.bigmodel.cn/api/paas/v4/audio/transcriptions\"")
        val serverOrigin = providers.gradleProperty("serverOrigin")
            .getOrElse("https://example.invalid").trimEnd('/')
        val originUri = URI(serverOrigin)
        require(originUri.scheme == "https" && originUri.host != null &&
            originUri.rawPath.isNullOrEmpty() && originUri.rawQuery == null &&
            originUri.rawFragment == null && '"' !in serverOrigin) {
            "serverOrigin must be an HTTPS origin"
        }
        buildConfigField("String", "SERVER_ORIGIN", "\"$serverOrigin\"")
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(files(sherpaAar))
    implementation("androidx.glance:glance-appwidget:1.2.0")
    implementation("androidx.glance:glance-material3:1.2.0")
    implementation("org.jetbrains.kotlin:kotlin-stdlib:2.3.21")
}

tasks.named("preBuild") {
    doFirst {
        val modelDir = asrPackages.dir("assets/asr/zipformer")
        check(sherpaAar.asFile.isFile && listOf(
            "encoder-epoch-99-avg-1.int8.onnx",
            "decoder-epoch-99-avg-1.onnx",
            "joiner-epoch-99-avg-1.int8.onnx",
            "tokens.txt",
        ).all { modelDir.file(it).asFile.isFile }) {
            "Missing offline ASR assets. Run python android/scripts/prepare_asr.py from the repository root."
        }
    }
}
