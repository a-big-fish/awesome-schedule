using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

namespace AwesomeInterview.NativeDemo.Data;

internal static class SyncFeedback
{
    internal const string RepeatEdit = "旧版本提交了单次日程编号。按整个系列重试会修改所有重复日程，请先核对时间。";

    static string? Field(string? name) => name switch
    {
        "title" => "标题", "type" => "日程类型", "start_at" => "开始时间", "end_at" => "结束时间",
        "timezone" => "时区", "repeat_weekdays" => "重复星期", "reminder_offsets_minutes" => "提醒时间",
        "skip_weekends" => "跳过周末", "workday_only" => "工作时段", "all_day" => "全天日程",
        "location_text" => "地点", "location_url" => "地图链接", "position" => "应聘岗位",
        "reference_links" => "参考资料", "note" => "备注", "completion_note" => "完成注释",
        "platform" => "会议平台", "meeting_url" => "会议链接", "room_number" => "会议号",
        "priority" or "priority_order" => "优先级", "occurrence_day" => "重复日期",
        "raw_text" => "邀请原文", "event_id" => "日程编号", "source_idea_id" => "来源点子",
        _ => null
    };

    // Validation objects can contain the entire original input. Use only known field names.
    internal static string? Describe(int status, string json)
    {
        try
        {
            using var data = JsonDocument.Parse(json);
            var root = data.RootElement;
            if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("detail", out var detail)) return null;
            if (status == 412)
            {
                if (detail.ValueKind != JsonValueKind.Object || !detail.TryGetProperty("fields", out var fields) ||
                    fields.ValueKind != JsonValueKind.Array) return null;
                var names = fields.EnumerateArray().Where(x => x.ValueKind == JsonValueKind.String)
                    .Select(x => Field(x.GetString())).OfType<string>().Distinct().Take(5);
                var labels = string.Join("、", names);
                return labels.Length == 0 ? null : $"其他设备也修改了{labels}。草稿已保留，请打开最新日程，核对后重新编辑。";
            }
            if (detail.ValueKind == JsonValueKind.String)
            {
                var text = detail.GetString()!.Trim();
                if (text.Length is > 0 and <= 500 && !text.Contains("input_value") && !text.Contains('\n')) return text;
            }
            if (status != 422 || detail.ValueKind != JsonValueKind.Array) return null;
            var errors = new List<string>();
            foreach (var error in detail.EnumerateArray())
            {
                if (error.ValueKind != JsonValueKind.Object || !error.TryGetProperty("loc", out var path) ||
                    path.ValueKind != JsonValueKind.Array) continue;
                var key = path.EnumerateArray().Where(x => x.ValueKind == JsonValueKind.String)
                    .Select(x => x.GetString()).FirstOrDefault(x => Field(x) != null);
                if (key == null) continue;
                errors.Add(key switch
                {
                    "title" => "标题须为 1–200 个字符",
                    "start_at" or "end_at" => $"请重新选择{Field(key)}，结束时间应晚于开始时间",
                    "repeat_weekdays" => "请重新选择重复星期并确保起止时间在同一天",
                    "reference_links" => "请核对参考资料链接，最多 20 条",
                    "note" or "completion_note" or "raw_text" => $"{Field(key)}最多 100000 个字符",
                    "event_id" => "日程编号无效，请从最新日历重新打开日程",
                    _ => $"请检查{Field(key)}"
                });
                if (errors.Count == 3) break;
            }
            return errors.Count == 0 ? null : string.Join("；", errors.Distinct()) + "。";
        }
        catch (JsonException) { return null; }
    }
}
