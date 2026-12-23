using System;
using System.Text.Json;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class WorkspaceRepository
{
    bool HasValidReceiptBody(SyncQueueItem item,JsonElement reply,JsonElement payload)
    {
        if(item.Endpoint==SyncQueueRules.EventEndpoint){
            var command=ReadEventCommand(item);if(command==null)return false;
            if(command.Action=="delete"){
                // Plain events answer with deleted_id; a soft-deleted repeat series may answer
                // with the event row carrying deleted_at instead.
                if(reply.TryGetProperty("deleted_id",out var deleted)&&deleted.ValueKind==JsonValueKind.String&&deleted.GetString()==item.EntityId)return true;
                if(payload.ValueKind!=JsonValueKind.Object)return false;
                var deletedEvent=ReadEventPayload(payload,Current!.UserId);
                return deletedEvent!=null&&deletedEvent.Id==item.EntityId&&deletedEvent.DeletedAt!=null;
            }
            if(payload.ValueKind!=JsonValueKind.Object)return false;
            var value=ReadEventPayload(payload,Current!.UserId);
            if(value==null||value.Id!=item.EntityId||string.IsNullOrWhiteSpace(value.Title)||value.EndAt<=value.StartAt)return false;
            try{_ = value.Zone;}catch(TimeZoneNotFoundException){return false;}catch(InvalidTimeZoneException){return false;}
            return true;
        }
        if(item.Endpoint==SyncQueueRules.TodoEndpoint){
            var command=ReadTodoCommand(item);if(command==null)return false;
            if(command.Action=="delete")
                return reply.ValueKind==JsonValueKind.Object && reply.TryGetProperty("deleted_id",out var deleted) &&
                    deleted.ValueKind==JsonValueKind.String && deleted.GetString()==item.EntityId;
            if(payload.ValueKind!=JsonValueKind.Object)return false;
            TodoData? value=null;
            try{value=payload.Deserialize<TodoData>(Wire.Json);}catch(JsonException){return false;}
            if(value==null||value.Id!=item.EntityId||value.OwnerId!=Current!.UserId||
                string.IsNullOrWhiteSpace(value.Title)||value.DueDate==default)return false;
            if(command.Action=="create")
                return command.Title is string title && value.Title==title.Trim() &&
                    command.DueDate is DateOnly due && value.DueDate==due;
            if(command.Action=="completion")
                return command.Completed is bool done && (value.CompletedAt!=null)==done;
            return false;
        }
        if(item.Endpoint!=SyncQueueRules.IdeaEndpoint||payload.ValueKind!=JsonValueKind.Object)return false;
        try{var value=payload.Deserialize<IdeaSyncPayload>(Wire.Json);return value!=null&&value.Id==item.EntityId&&!string.IsNullOrWhiteSpace(value.Title)&&value.Status is "pending" or "abandoned";}
        catch(JsonException){return false;}
    }
}
