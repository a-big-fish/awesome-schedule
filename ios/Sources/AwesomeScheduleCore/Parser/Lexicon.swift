import Foundation

// Copy of `app/service/schedule_nlp/lexicon.json`. Order is preserved because
// the reference parser relies on it for tie-breaking.

enum Lexicon {
    static let placeNames: [String] = [
        "天府三街", "望京", "中关村", "科创中心", "公司", "办公室", "会议室", "线上", "腾讯会议", "飞书会议",
    ]

    static let placePrefixes: [String] = [
        "会议地点是", "地点是", "地点", "地址是", "地址", "位于", "前往", "到达", "在", "去", "到",
    ]

    static let placeSuffixes: [String] = [
        "会议室", "报告厅", "办公室", "实验室", "教室", "图书馆", "地铁站", "车站", "机场", "公司",
        "学校", "大厦", "广场", "中心", "园区", "街", "路", "巷", "楼", "层", "栋", "座", "厅", "馆",
        "酒店", "餐厅", "湾",
    ]

    static let eventVerbs: [String] = [
        "开项目周会", "开部门会", "开项目会", "开碰头会", "开例会", "开周会", "开个会", "开会", "讨论",
        "面试", "笔试", "参加", "吃饭", "打球", "用餐", "值班", "出差", "上线", "评审", "培训",
        "交材料", "交作业", "提交", "写报告", "整理", "打电话", "修复", "复盘", "见面", "休假",
        "看书", "健身", "办事", "会合", "见",
    ]

    static let vaguePlaces: [String] = [
        "老地方", "那里", "那边", "某处", "某个地方", "那个地方", "这里",
    ]
}
