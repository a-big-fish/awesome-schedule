import java.net.URI
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

plugins {
    id("com.android.application")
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

android {
    namespace = "xyz.hunaochufang.awesomeinterview"
    compileSdk = 36

    buildFeatures { buildConfig = true }
    sourceSets.getByName("debug").assets.srcDir("../../tests/fixtures")
    buildTypes.getByName("debug") {
        if (providers.gradleProperty("emulatorFixture").orNull == "true") {
            applicationIdSuffix = ".acceptance"
            buildConfigField("String", "SERVER_ORIGIN", "\"http://10.0.2.2:8878\"")
        }
    }

    defaultConfig {
        applicationId = "xyz.hunaochufang.awesomeinterview"
        minSdk = 26
        targetSdk = 36
        versionCode = versionCodeOverride ?: (1000 + gitCount)
        versionName = versionNameOverride ?: "1.4.0-alpha4.$gitCount-$gitSha.$buildStamp"
        buildConfigField("String", "BUILD_SHA", "\"$gitSha\"")
        buildConfigField("String", "BUILD_STAMP", "\"$buildStamp\"")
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
