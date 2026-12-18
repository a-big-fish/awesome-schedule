import Foundation
import AwesomeScheduleCore

/// Owns the Keychain-backed session and the per-account install identity.
///
/// The install ID is written to both the Keychain and `UserDefaults`. The
/// Keychain survives an uninstall while the sandbox copy does not, so a
/// missing sandbox copy means a fresh install or a reinstall: residual
/// credentials are cleared and a new install ID is generated (PRD §3.7).
@MainActor
public final class AccountStore {
    public let keychain: KeychainStore
    public let persistence: PersistenceController

    private let defaults: UserDefaults
    private static let sandboxInstallIDKey = "com.awesomeschedule.ios.install_id"

    private enum Keys {
        static let installID = "install_id"
        static let currentOwner = "current_owner"

        static func sessionCookie(_ owner: String) -> String { "session_cookie:\(owner)" }
        static func sessionExpiry(_ owner: String) -> String { "session_expiry:\(owner)" }
        static func personalKey(_ owner: String) -> String { "personal_glm_key:\(owner)" }
    }

    public init(
        keychain: KeychainStore = KeychainStore(),
        persistence: PersistenceController,
        defaults: UserDefaults? = nil
    ) {
        self.keychain = keychain
        self.persistence = persistence
        self.defaults = defaults ?? .standard
    }

    // MARK: - Install identity

    public func installID() -> String {
        let sandboxID = defaults.string(forKey: Self.sandboxInstallIDKey)
        let keychainID: String? = (try? keychain.string(for: Keys.installID)) ?? nil

        if let sandboxID, !sandboxID.isEmpty {
            if keychainID != sandboxID {
                try? keychain.setString(sandboxID, for: Keys.installID)
            }
            return sandboxID
        }

        // Sandbox copy is gone, so this is a fresh install or a reinstall.
        // Clear any Keychain residue (session, personal key, old install ID)
        // before issuing a new identity.
        try? keychain.deleteAll()

        let newID = UUID().uuidString
        try? keychain.setString(newID, for: Keys.installID)
        defaults.set(newID, forKey: Self.sandboxInstallIDKey)
        return newID
    }

    // MARK: - Session

    public func saveSession(owner: String, cookie: String, expiresAt: Date) throws {
        try keychain.setString(cookie, for: Keys.sessionCookie(owner))
        try keychain.setString(ISO8601.format(expiresAt), for: Keys.sessionExpiry(owner))
        try keychain.setString(owner, for: Keys.currentOwner)
    }

    public func restoreSession() throws -> (owner: String, cookie: String, expiresAt: Date)? {
        guard let owner = try keychain.string(for: Keys.currentOwner), !owner.isEmpty else {
            return nil
        }
        guard let cookie = try keychain.string(for: Keys.sessionCookie(owner)), !cookie.isEmpty,
              let expiryText = try keychain.string(for: Keys.sessionExpiry(owner)),
              let expiresAt = ISO8601.parse(expiryText)
        else {
            try clearSession()
            return nil
        }
        guard expiresAt > Date() else {
            try clearSession()
            return nil
        }
        return (owner: owner, cookie: cookie, expiresAt: expiresAt)
    }

    public func clearSession() throws {
        if let owner = try keychain.string(for: Keys.currentOwner), !owner.isEmpty {
            try keychain.delete(Keys.sessionCookie(owner))
            try keychain.delete(Keys.sessionExpiry(owner))
        }
        try keychain.delete(Keys.currentOwner)
    }

    // MARK: - Personal key

    public func personalKey(owner: String) throws -> String? {
        try keychain.string(for: Keys.personalKey(owner))
    }

    public func savePersonalKey(owner: String, key: String) throws {
        try keychain.setString(key, for: Keys.personalKey(owner))
    }

    public func deletePersonalKey(owner: String) throws {
        try keychain.delete(Keys.personalKey(owner))
    }

    // MARK: - Logout

    /// Clears the account's session, personal key and local partition. The
    /// install ID is intentionally preserved.
    public func logout(owner: String) throws {
        try keychain.delete(Keys.sessionCookie(owner))
        try keychain.delete(Keys.sessionExpiry(owner))
        try keychain.delete(Keys.personalKey(owner))
        try persistence.deleteAccount(owner: owner)
        if let current = try keychain.string(for: Keys.currentOwner), current == owner {
            try keychain.delete(Keys.currentOwner)
        }
    }
}
