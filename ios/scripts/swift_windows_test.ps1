# Build or test the Foundation-only AwesomeScheduleCore package on Windows.
#
# The iOS app target (SwiftUI/UIKit/SwiftData/AVFoundation/UserNotifications)
# still requires macOS + Xcode. This script only covers the core package.
#
# Prerequisites:
#   - Swift for Windows toolchain (default: %LOCALAPPDATA%\Programs\Swift)
#   - Visual Studio Build Tools with the MSVC C++ toolset
#   - Windows 10 SDK
#
# Usage:
#   pwsh ios/scripts/swift_windows_test.ps1
#   pwsh ios/scripts/swift_windows_test.ps1 -BuildOnly
#   pwsh ios/scripts/swift_windows_test.ps1 -SwiftRoot "C:\Library\Developer" -VsBuildTools "C:\Program Files\Microsoft Visual Studio\2022\BuildTools"
param(
    [string]$SwiftRoot = (Join-Path $env:LOCALAPPDATA "Programs\Swift"),
    [string]$VsBuildTools = "D:\VSBuildTools",
    [switch]$BuildOnly
)

$ErrorActionPreference = "Stop"

$toolchain = Join-Path $SwiftRoot "Toolchains\6.4.3+Asserts\usr\bin"
$runtime = Join-Path $SwiftRoot "Runtimes\6.4.3\usr\bin"
$sdk = Join-Path $SwiftRoot "Platforms\6.4.3\Windows.platform\Developer\SDKs\Windows.sdk"
$vcvars = Join-Path $VsBuildTools "VC\Auxiliary\Build\vcvars64.bat"

if (-not (Test-Path $vcvars)) {
    throw "vcvars64.bat not found at $vcvars. Pass -VsBuildTools with the Visual Studio Build Tools root."
}
if (-not (Test-Path (Join-Path $toolchain "swift.exe"))) {
    throw "swift.exe not found under $toolchain. Pass -SwiftRoot with the Swift installation root."
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ios = Join-Path $repo "ios"
$command = if ($BuildOnly) {
    "swift build --package-path `"$ios`""
} else {
    "swift test --package-path `"$ios`""
}

$bat = @"
@echo off
call "$vcvars" >nul
set "PATH=$toolchain;$runtime;%PATH%"
set "SDKROOT=$sdk"
$command
"@

$temp = Join-Path $env:TEMP "awesome-schedule-swift-windows.bat"
Set-Content -Path $temp -Value $bat -Encoding ASCII
& cmd /c $temp
exit $LASTEXITCODE
