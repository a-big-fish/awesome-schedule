#!/usr/bin/env bash
# macOS build/test entry point for Awesome Schedule iOS.
#
# Usage:
#   bash ios/scripts/build_and_test.sh [simulator-name]
#   DEVICE_ID=<udid> bash ios/scripts/build_and_test.sh [simulator-name]
#
# Requires macOS with Xcode 26 (Swift 6), XcodeGen, and an iOS 17+ simulator
# runtime. The core package tests run with `swift test`; the app and UI tests
# run with `xcodebuild`. A real-device build is added when DEVICE_ID is set.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
IOS="$ROOT/ios"
SIMULATOR="${1:-iPhone 16}"

cd "$IOS"

echo "==> xcodegen generate"
xcodegen generate

echo "==> swift test (AwesomeScheduleCore)"
swift test --package-path "$IOS"

echo "==> xcodebuild build (simulator: $SIMULATOR)"
xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule \
  -destination "platform=iOS Simulator,name=$SIMULATOR" build

echo "==> xcodebuild test (UI tests, simulator: $SIMULATOR)"
xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule \
  -destination "platform=iOS Simulator,name=$SIMULATOR" test

if [[ -n "${DEVICE_ID:-}" ]]; then
  echo "==> xcodebuild build (device: $DEVICE_ID)"
  xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule \
    -destination "platform=iOS,id=$DEVICE_ID" build
fi

echo "==> done"
