import Foundation
import XCTest
@testable import AwesomeScheduleCore

final class SpeechRoutingTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func makeContext(
        signedIn: Bool = true,
        online: Bool = true,
        duration: TimeInterval = 10
    ) -> SpeechContext {
        SpeechContext(signedIn: signedIn, online: online, duration: duration, now: now)
    }

    private func makeSettings(
        cloudASREnabled: Bool = true,
        personalASREnabled: Bool = false,
        personalKeyConfigured: Bool = false,
        personalCooldownUntil: Date? = nil
    ) -> SpeechSettings {
        SpeechSettings(
            cloudASREnabled: cloudASREnabled,
            personalASREnabled: personalASREnabled,
            personalKeyConfigured: personalKeyConfigured,
            personalCooldownUntil: personalCooldownUntil
        )
    }

    func testSignedOutRoutesLocal() {
        XCTAssertEqual(
            SpeechRouting.route(settings: makeSettings(), context: makeContext(signedIn: false)),
            .local
        )
    }

    func testOfflineRoutesLocal() {
        XCTAssertEqual(
            SpeechRouting.route(settings: makeSettings(), context: makeContext(online: false)),
            .local
        )
    }

    func testCloudDisabledRoutesLocal() {
        XCTAssertEqual(
            SpeechRouting.route(
                settings: makeSettings(cloudASREnabled: false),
                context: makeContext()
            ),
            .local
        )
    }

    func testPersonalEngineUsedWithinDurationLimit() {
        let settings = makeSettings(personalASREnabled: true, personalKeyConfigured: true)
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 30)),
            .personal
        )
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 10)),
            .personal
        )
    }

    func testPersonalEngineFallsBackToBaiduOverDurationLimit() {
        let settings = makeSettings(personalASREnabled: true, personalKeyConfigured: true)
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 30.5)),
            .baidu
        )
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 60)),
            .baidu
        )
    }

    func testPersonalCooldownRoutesLocal() {
        let settings = makeSettings(
            personalASREnabled: true,
            personalKeyConfigured: true,
            personalCooldownUntil: now.addingTimeInterval(60)
        )
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 10)),
            .local
        )
    }

    func testExpiredPersonalCooldownAllowsPersonal() {
        let settings = makeSettings(
            personalASREnabled: true,
            personalKeyConfigured: true,
            personalCooldownUntil: now.addingTimeInterval(-1)
        )
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 10)),
            .personal
        )
    }

    func testPersonalDisabledRoutesBaidu() {
        let settings = makeSettings(personalASREnabled: false, personalKeyConfigured: true)
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 10)),
            .baidu
        )
    }

    func testPersonalKeyMissingRoutesBaidu() {
        let settings = makeSettings(personalASREnabled: true, personalKeyConfigured: false)
        XCTAssertEqual(
            SpeechRouting.route(settings: settings, context: makeContext(duration: 10)),
            .baidu
        )
    }

    func testFallbackAlwaysReturnsLocal() {
        let settings = makeSettings(personalASREnabled: true, personalKeyConfigured: true)
        let context = makeContext()
        XCTAssertEqual(SpeechRouting.fallback(from: .baidu, settings: settings, context: context), .local)
        XCTAssertEqual(SpeechRouting.fallback(from: .personal, settings: settings, context: context), .local)
        XCTAssertEqual(SpeechRouting.fallback(from: .local, settings: settings, context: context), .local)
    }

    func testPersonalCooldownIsThirtyMinutes() {
        XCTAssertEqual(
            SpeechRouting.personalCooldown(until: now),
            now.addingTimeInterval(30 * 60)
        )
    }
}
