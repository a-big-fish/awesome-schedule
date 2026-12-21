package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.Normalizer;
import java.time.DateTimeException;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.YearMonth;
import java.time.ZonedDateTime;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Pure draft generation. No Android context, account, model, or network dependencies. */
final class LocalEventParser {
    private static final String NUM = "[0-9零〇一二两三四五六七八九十]{1,3}";
    private static final String DAY = "(?:大后天|后天|明天|今天|昨天|(?:下下|下|本|这)?(?:周|星期|礼拜)[一二三四五六日天]|"
            + "(?:(?:[0-9]{4}年)?" + NUM + "月)?" + NUM + "[日号])";
    private static final Pattern DATE = Pattern.compile(DAY);
    private static final Pattern CALENDAR = Pattern.compile("(?:(?:(\\d{4})年)?(" + NUM + ")月)?(" + NUM + ")[日号]");
    private static final Pattern SPAN = Pattern.compile("明天[、,和]?后天|明后天|这两天|(?:这|本|下)(?:周(?![一二三四五六日天末])|个月|月)(?:每天)?");
    private static final Pattern CLOCK = Pattern.compile("(凌晨|早上|早晨|上午|中午|下午|傍晚|晚上)?\\s*("
            + NUM + ")(?:点|时(?!间)|:)(半|一刻|三刻|" + NUM + "分?)?");
    private static final Pattern LENGTH = Pattern.compile("(提前|持续)?(半|" + NUM + ")(?:个)?(小时|分钟|天)(提醒我?|后)?");
    private static final Pattern LOCATION = Pattern.compile("(?:地点(?:是|在|为|:)?|在|去|到)(.{1,80}?)(?=需要|要开|参加|开会|开个会|开一场会|讨论|用餐|面试|交材料|见面|聚餐|上课|[,。]|$)");
    private static final String INVALID = "日期或时间不明确，请核对后重试。";

    private static int number(String value) {
        if (Character.isDigit(value.charAt(0))) return Integer.parseInt(value);
        String text = value.replace('两','二').replace('〇','零');
        int ten = text.indexOf('十');
        if (ten >= 0) return (ten == 0 ? 1 : number(text.substring(0, ten))) * 10
                + (ten == text.length() - 1 ? 0 : number(text.substring(ten + 1)));
        int result = 0;
        for (char c : text.toCharArray()) result = result * 10 + "零一二三四五六七八九".indexOf(c);
        return result;
    }

    private static LocalDate date(String token, LocalDate today) {
        switch (token) {
            case "今天": return today;
            case "昨天": return today.minusDays(1);
            case "明天": return today.plusDays(1);
            case "后天": return today.plusDays(2);
            case "大后天": return today.plusDays(3);
        }
        Matcher cal = CALENDAR.matcher(token);
        if (!cal.matches()) {
            int weekday = "一二三四五六日".indexOf(token.replace('天','日').charAt(token.length()-1)) + 1;
            return today.with(java.time.DayOfWeek.of(weekday))
                    .plusWeeks(token.startsWith("下下") ? 2 : token.startsWith("下") ? 1 : 0);
        }
        int day = number(cal.group(3));
        if (cal.group(2) != null) {
            int month = number(cal.group(2));
            if (cal.group(1) != null) return LocalDate.of(Integer.parseInt(cal.group(1)), month, day);
            for (int y = today.getYear(); y <= today.getYear()+8; y++) {
                YearMonth ym = YearMonth.of(y, month);
                if (ym.isValidDay(day) && !ym.atDay(day).isBefore(today)) return ym.atDay(day);
            }
        } else {
            YearMonth ym = YearMonth.from(today);
            for (int i = 0; i < 3; i++, ym = ym.plusMonths(1)) {
                if (ym.isValidDay(day) && !ym.atDay(day).isBefore(today)) return ym.atDay(day);
            }
        }
        throw new IllegalArgumentException(INVALID);
    }

    private static LocalTime clock(Matcher match, LocalTime first, boolean soon) {
        int hour = number(match.group(2));
        String part = match.group(1), minutes = match.group(3);
        if (match.group().contains(":") && (minutes == null || !minutes.matches("[0-9]{2}")))
            throw new IllegalArgumentException(INVALID);
        int minute = minutes == null ? 0 : minutes.equals("半") ? 30 : minutes.equals("一刻") ? 15
                : minutes.equals("三刻") ? 45 : number(minutes.replace("分", ""));
        if (part != null) {
            if (hour < 12 && part.matches("下午|傍晚|晚上|中午") && !(part.equals("中午") && hour >= 10)) hour += 12;
            if (hour == 12 && part.matches("凌晨|晚上")) hour = 0;
        } else if (!match.group().contains(":")) {
            if (!soon && first == null && hour >= 1 && hour < 12)
                throw new IllegalArgumentException("请说明上午或下午，或输入 24 小时制时间。");
            if (first != null && hour < 12 && (first.getHour() >= 12 || first.getHour() >= 10 && hour < 6)) hour += 12;
        }
        return LocalTime.of(hour, minute);
    }

    static JSONObject parse(String source, ZonedDateTime now, String workStart, String workEnd) throws JSONException {
        try {
            return draft(source, now, LocalTime.parse(workStart), LocalTime.parse(workEnd));
        } catch (DateTimeException e) {
            throw new IllegalArgumentException(INVALID);
        }
    }

    private static JSONObject draft(String source, ZonedDateTime now, LocalTime workStart, LocalTime workEnd) throws JSONException {
        if (source.trim().isEmpty() || source.length() > 500) throw new IllegalArgumentException("请输入 1–500 字的日程。");
        String text = Normalizer.normalize(source, Normalizer.Form.NFKC)
                .replace("今晚", "今天晚上").replace("明晚", "明天晚上").replace("明早", "明天早上")
                .replaceAll("(?<=\\d{4})-(\\d{1,2})-(\\d{1,2})", "年$1月$2日")
                .replaceAll("(?<=[0-9一二三四五六七八九十日天号点分半])[-–—~至](?=(?:上午|下午|明天|后天|周|[0-9一二三四五六七八九十]))", "到")
                .replaceAll("([0-9一二两三四五六七八九十])到(?=[0-9一二两三四五六七八九十]+点)", "$1点到")
                .replaceAll("吧(?=点)", "八").replaceAll("会是(?=开会)", "会议室");
        if (text.replace("这周每天", "").replace("这个月每天", "").matches("(?s).*(每周|每天|每月|老地方).*")
                || text.matches("^(删除|取消|修改|改期).*"))
            throw new IllegalArgumentException("请用手动表单确认重复规则、地点或操作。");
        boolean noReminder = text.matches("(?s).*(?:不需要提醒|不用提醒|不要提醒|无需提醒|不必提醒|不设置提醒|不设提醒|关闭提醒|取消提醒|不提醒).*");
        text = text.replaceAll("不需要提醒|不用提醒|不要提醒|无需提醒|不必提醒|不设置提醒|不设提醒|关闭提醒|取消提醒|不提醒", "");
        text = text.replaceAll("开始时提醒我?|开始时通知我?", "");
        JSONArray reminders = new JSONArray(), assumptions = new JSONArray();
        int delay = -1, duration = 60;
        Matcher length = LENGTH.matcher(text);
        StringBuffer cleaned = new StringBuffer();
        while (length.find()) {
            if (length.group(1) == null && length.group(4) == null
                    && (length.group(3).equals("天") || length.end() != text.length())) continue;
            int unit = length.group(3).equals("天") ? 1440 : length.group(3).equals("小时") ? 60 : 1;
            int amount = length.group(2).equals("半") ? unit/2 : number(length.group(2))*unit;
            if (amount <= 0) throw new IllegalArgumentException(INVALID);
            if ("提前".equals(length.group(1))) {
                if (!java.util.Arrays.asList(10,30,60,180,1440).contains(amount))
                    throw new IllegalArgumentException("请在表单里选择提醒提前量。");
                reminders.put(amount);
            } else if ("后".equals(length.group(4))) delay = amount;
            else if (length.group(4) == null) duration = amount;
            else continue;
            length.appendReplacement(cleaned, "");
        }
        text = length.appendTail(cleaned).toString().trim();
        if (noReminder) reminders = new JSONArray();
        else if (reminders.length() == 0) reminders.put(0);
        LocalDate today = now.toLocalDate(), day = today, last = null;
        boolean tomorrowEnd = text.contains("到次日");
        if (tomorrowEnd) text = text.replace("到次日", "到");
        String withoutSoon = text.replaceFirst("^(?:等|过|待)一?会儿?", "");
        boolean soon = !withoutSoon.equals(text);
        text = withoutSoon;
        Matcher span = SPAN.matcher(text);
        boolean task = span.find();
        boolean wholePeriod = task && span.group().endsWith("每天");
        if (task) {
            String phrase = span.group();
            if (wholePeriod) {
                day = phrase.contains("周") ? today.with(java.time.DayOfWeek.MONDAY) : today.withDayOfMonth(1);
                assumptions.put("按一条跨天任务安排，不会每天重复。");
            }
            if (phrase.contains("周")) {
                if (phrase.startsWith("下")) day = today.with(java.time.DayOfWeek.MONDAY).plusWeeks(1);
                last = day.with(java.time.DayOfWeek.SUNDAY);
            } else if (phrase.contains("月")) {
                if (phrase.startsWith("下")) day = today.plusMonths(1).withDayOfMonth(1);
                last = day.withDayOfMonth(day.lengthOfMonth());
            } else {
                if (phrase.startsWith("明")) day = today.plusDays(1);
                last = day.plusDays(1);
            }
            text = span.replaceFirst("");
            if (wholePeriod) text = text.replaceFirst("^都", "");
        }
        if (text.contains("周末") || text.contains("改天") || text.contains("下个月"))
            throw new IllegalArgumentException("请写明具体日期。");
        Matcher dates = DATE.matcher(text);
        boolean dated = dates.find();
        if (dated) {
            if (task || delay >= 0) throw new IllegalArgumentException(INVALID);
            day = date(dates.group(), today);
            int before = dates.start(), after = dates.end();
            if (dates.find()) {
                if (!text.substring(after, dates.start()).contains("到")) throw new IllegalArgumentException("请一次只安排一件事。");
                last = date(dates.group(), day);
                if (text.substring(after, dates.start()).trim().equals("到")) after = dates.end();
                if (last.isBefore(day) || dates.find()) throw new IllegalArgumentException(INVALID);
            }
            text = text.substring(0, before) + DATE.matcher(text.substring(after)).replaceAll("");
        }
        boolean explicitAllDay = text.contains("全天");
        text = text.replace("全天", "");
        ZonedDateTime start, end;
        Matcher times = CLOCK.matcher(text);
        boolean timed = times.find() && !(task && times.group().trim().equals("一点") && times.group(1) == null);
        boolean allDay = false;
        if (!timed && !task && text.matches("(?s).*(?:[:：][0-9]|点半|[0-9]点).*")) throw new IllegalArgumentException(INVALID);
        if (delay >= 0) {
            if (timed || task || explicitAllDay) throw new IllegalArgumentException(INVALID);
            start = now.withSecond(0).withNano(0).plusMinutes(delay);
            end = start.plusMinutes(duration);
        } else if (timed) {
            if (explicitAllDay) throw new IllegalArgumentException(INVALID);
            if (tomorrowEnd) {
                if (last != null) throw new IllegalArgumentException(INVALID);
                last = day.plusDays(1);
            }
            LocalTime first = clock(times, null, soon);
            if (soon && !dated && !task) {
                if (!first.isAfter(now.toLocalTime()) && first.getHour() < 12 && times.group(1) == null
                        && !times.group().contains(":") && first.plusHours(12).isAfter(now.toLocalTime()))
                    first = first.plusHours(12);
                if (!first.isAfter(now.toLocalTime())) day = day.plusDays(1);
            }
            start = day.atTime(first).atZone(now.getZone());
            int before = times.start(), after = times.end();
            String between = "";
            if (times.find()) {
                String gap = text.substring(after, times.start()).trim();
                if (!gap.endsWith("到")) throw new IllegalArgumentException(INVALID);
                between = gap.substring(0, gap.length()-1);
                LocalTime second = clock(times, first, false);
                end = (last == null ? day : last).atTime(second).atZone(now.getZone());
                if (last == null && "凌晨".equals(times.group(1)) && first.getHour() >= 18) end = end.plusDays(1);
                after = times.end();
                if (times.find()) throw new IllegalArgumentException(INVALID);
            } else {
                end = (last == null ? start : last.atTime(first).atZone(now.getZone())).plusMinutes(duration);
                assumptions.put("按 " + duration + " 分钟安排，请核对结束时间。");
            }
            text = text.substring(0, before) + between + text.substring(after);
            text = text.replaceFirst("^\\s*开始", "");
        } else if (wholePeriod || (task && explicitAllDay)) {
            allDay = true;
            start = day.atStartOfDay(now.getZone());
            end = last.plusDays(1).atStartOfDay(now.getZone());
        } else if (task) {
            start = day.atTime(workStart).atZone(now.getZone());
            end = last.atTime(workEnd).atZone(now.getZone());
            assumptions.put("使用工作时段作为任务起止时间。");
        } else {
            if (soon || tomorrowEnd || !dated || text.matches("(?s).*(早上|上午|中午|下午|晚上|凌晨).*")) throw new IllegalArgumentException(INVALID);
            allDay = true;
            start = day.atStartOfDay(now.getZone());
            end = (last == null ? day : last).plusDays(1).atStartOfDay(now.getZone());
            if (!explicitAllDay) assumptions.put("未指定时刻，按全天安排。");
        }
        if (duration != 60 && !timed && delay < 0) throw new IllegalArgumentException(INVALID);
        if (!end.isAfter(start)) throw new IllegalArgumentException(INVALID);
        text = text.replaceFirst("^[,。\\s]*", "").replaceFirst("^我?(?:需要|要|打算|提醒我)", "");
        String place = "";
        Matcher location = LOCATION.matcher(text);
        if (location.find() && !(location.start() == 0 && location.end() == text.length())
                && (!location.group().startsWith("到") || location.end() < text.length())
                && !location.group(1).matches(".*(完成|之后|之前|提交).*")) {
            place = location.group(1).trim();
            text = location.replaceFirst("");
        } else if (text.matches("^.+会议室[A-Za-z0-9]*开会.*")) {
            place = text.substring(0, text.indexOf("开会"));
            text = text.substring(place.length());
        }
        String title = text.replaceAll("^[,。\\s]+|[,。\\s]+$", "").replaceFirst("^我?(?:需要|要|打算)", "").trim();
        if (title.isEmpty() || title.length() > 200) throw new IllegalArgumentException("请补充或缩短日程标题。");
        String type = title.contains("面试") ? "interview" : title.matches(".*(开会|会议|开个会|例会|周会|开一场会).*") ? "meeting" : "personal";
        return new JSONObject().put("source_text", source).put("title", title).put("event_type", type)
                .put("timezone", now.getZone().getId()).put("start_at", start.toOffsetDateTime().toString())
                .put("end_at", end.toOffsetDateTime().toString()).put("all_day", allDay).put("workday_only", false)
                .put("location_text", place).put("priority", 10).put("reminder_offsets_minutes", reminders)
                .put("assumptions", assumptions);
    }
}
