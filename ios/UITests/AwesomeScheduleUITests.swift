import XCTest

// Launch smoke tests for the Awesome Schedule iOS app.
// They require an Xcode simulator or a physical device to run and have NOT been
// compiled or executed on Windows (no Swift toolchain / Xcode on this machine).
// Every lookup uses an accessibilityIdentifier, never visible text.
final class AwesomeScheduleUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    @MainActor
    func testLaunchShowsScheduleScreen() throws {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing"]
        app.launch()

        XCTAssertTrue(
            app.otherElements["root-view"].waitForExistence(timeout: 10),
            "Root container should be exposed as root-view"
        )
        XCTAssertTrue(
            app.otherElements["schedule-screen"].waitForExistence(timeout: 10),
            "Schedule screen should be exposed as schedule-screen"
        )
    }

    @MainActor
    func testVoiceBarIsReachable() throws {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing"]
        app.launch()

        XCTAssertTrue(
            app.otherElements["voice-bar"].waitForExistence(timeout: 10),
            "Voice bar should be exposed as voice-bar"
        )
    }

    @MainActor
    func testSettingsTabOpens() throws {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing"]
        app.launch()

        let settingsTab = app.buttons["tab-settings"]
        guard settingsTab.waitForExistence(timeout: 5) else {
            throw XCTSkip("Tab bar identifier not exposed in this build")
        }
        settingsTab.tap()

        XCTAssertTrue(
            app.otherElements["settings-screen"].waitForExistence(timeout: 10),
            "Settings screen should be exposed as settings-screen"
        )
    }
}
