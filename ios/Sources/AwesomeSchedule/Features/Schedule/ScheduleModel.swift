import Foundation
import Observation
import AwesomeScheduleCore

/// View-local state for the schedule screen. `AppModel` owns data and sync;
/// this model only tracks which sheet, alert or dialog is open.
@MainActor
@Observable
final class ScheduleModel {
    enum EditorMode: Equatable {
        case new(day: Date, startMinute: Int)
        case edit(Event)
    }

    var isShowingEditor = false
    var editorMode: EditorMode = .new(day: Date(), startMinute: 9 * 60)
    var selectedEvent: Event?
    var selectedEventDay: Date = Date()
    var isShowingDetail = false
    var conflictTitles: [String] = []
    var conflictOperationID: String?
    var isShowingConflict = false
    var isShowingDeleteConfirm = false
    var completionNote = ""
    var isShowingCompletionNote = false

    func presentNewEvent(day: Date, startMinute: Int) {
        editorMode = .new(day: day, startMinute: startMinute)
        isShowingEditor = true
    }

    func presentEdit(_ event: Event) {
        editorMode = .edit(event)
        isShowingEditor = true
    }

    func presentDetail(event: Event, day: Date) {
        selectedEvent = event
        selectedEventDay = day
        isShowingDetail = true
    }

    func presentConflict(titles: [String], operationID: String) {
        conflictTitles = titles
        conflictOperationID = operationID
        isShowingConflict = true
    }

    func clearConflict() {
        conflictTitles = []
        conflictOperationID = nil
        isShowingConflict = false
    }
}
