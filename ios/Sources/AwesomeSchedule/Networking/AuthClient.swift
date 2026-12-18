import Foundation
import AwesomeScheduleCore

/// Stops URLSession from following redirects so `/auth/logout`'s 303 stays visible.
final class NoRedirectDelegate: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }
}

public extension APIClient {
    /// Reads the guest CSRF token and invite policy for the login form.
    ///
    /// The server also sets the `schedule_guest_csrf` cookie, which the login
    /// request must send back. The request must carry `Accept: application/json`
    /// or the server answers with the HTML login page instead.
    func formConfig() async throws -> FormConfig {
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "GET",
            path: "/auth/form-config"
        )
        let (data, response) = try await HTTPTransport.perform(request, using: authSession)
        guard (200..<300).contains(response.statusCode) else {
            throw HTTPTransport.authError(status: response.statusCode, data: data, response: response)
        }
        return try HTTPTransport.decode(FormConfig.self, from: data)
    }

    /// Signs in with the guest CSRF token from `formConfig()`.
    ///
    /// A 200 response sets the `schedule_session` cookie in shared storage.
    /// Any other status throws; the caller re-reads `formConfig()` before
    /// retrying so a stale guest CSRF token is refreshed.
    func login(identifier: String, password: String, csrfToken: String) async throws {
        let body = HTTPTransport.formBody([
            ("identifier", identifier),
            ("password", password),
            ("csrf_token", csrfToken),
        ])
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "POST",
            path: "/auth/login",
            contentType: HTTPHeader.form,
            body: body
        )
        let (data, response) = try await HTTPTransport.perform(request, using: authSession)
        guard response.statusCode == 200 else {
            throw HTTPTransport.authError(status: response.statusCode, data: data, response: response)
        }
    }

    /// Signs out with the session CSRF token and clears local cookies.
    ///
    /// The server answers with a 303 redirect, which the auth session does not
    /// follow; any 2xx/3xx response counts as success. A 403 means the CSRF
    /// token was stale and the session is still active.
    func logout(csrfToken: String) async throws {
        let body = HTTPTransport.formBody([("csrf_token", csrfToken)])
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "POST",
            path: "/auth/logout",
            contentType: HTTPHeader.form,
            body: body
        )
        let (data, response) = try await HTTPTransport.perform(request, using: authSession)
        switch response.statusCode {
        case 200..<400:
            clearCookies()
        case 403:
            throw APIError.forbidden
        default:
            throw HTTPTransport.authError(status: response.statusCode, data: data, response: response)
        }
    }
}
