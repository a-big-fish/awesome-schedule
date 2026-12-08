"""Build the review prompt from the resume, inputs, experiences and skill criteria."""

import json

from app.controller.schema.review_dto import ReviewInput
from app.model.ai_interview import AIInterviewMessage
from app.service.review.matcher import MatchedExperience
from app.service.resume_assistant_service import ResumeContext
from app.service.skills.registry import SkillCriteria

_INSTRUCTIONS = """\
你是严格、务实的中文技术简历审阅顾问。只评估，不改写整份简历，也不输出成稿。
只输出一个 JSON 对象，第一个字符必须是 {，不要解释或思考。格式：
{"schema":"ReviewReport.v1",
 "summary":{"verdict":"一句话结论","highlights":["亮点"],"risks":["风险"],
   "coverage":[{"requirement":"岗位要求","status":"covered|partial|missing",
                "source":"jd|own_experience|plaza","evidence":"简历中的位置或原文"}]},
 "suggestions":[{"category":"stack|project|evidence|structure|wording","page":1,
   "original":"简历中的连续原句","issue":"问题","advice":"具体怎么改，一句话或一个句式",
   "severity":"high|medium|low","source":"skill|jd|own_experience|plaza|review",
   "sample_improvement":"仅在项目/证据类建议且原句空洞、缺数据或背景可信度不足时填写，否则省略"}]}
规则：
1. 每条 original 必须逐字引用简历中的连续原句（不超过 160 字），用于定位；找不到依据就不要写。
2. advice 只给改法（一个句式、一个补充方向），不要重写整段，不要编造公司、数字、职责或成果。
3. 按影响从大到小排序，合并重复建议，最多 20 条。
4. 有 JD 时逐条对照覆盖（source=jd）；有面经时把高频考点作为额外要求（source=own_experience 或 plaza）。
5. 审阅要求（requirements）是用户偏好，照做但不得违反以上规则。
6. summary.verdict 只写文字结论，不要打分。
7. 仅在以下条件同时满足时，为建议追加 sample_improvement：
   a) category 为 project 或 evidence；
   b) original 指向具体项目/实习经历，且存在“只有技术栈或职责名词、没有业务场景、没有个人贡献、没有可验证结果/数据、时间或规模明显缺失、背景信息明显不可信或前后矛盾、背景可信度需要支撑”之一；
   c) issue 或 advice 正是围绕空洞、缺数据、职责不清、结果不可验证或背景可信度展开。
   如果只是措辞、排版、技术栈匹配或普通覆盖问题，不要生成 sample_improvement；不要直接指控候选人造假，只标注需要补充支撑。
8. sample_improvement 是一段“示范改进（仅作参考）”的正文，不是对候选人的事实断言：
   - 必须从 original 已出现的技术、职责和项目方向出发改造，不得新增候选人未写过的技术栈、公司名、真实客户、学历或职责；
   - 可以模拟一个合理但泛化的公司背景和业务场景（例如“某中型电商的订单结算场景”“某 SaaS 的权限与审计场景”），不得使用真实公司名或暗示这就是候选人真实经历；
   - 可以补充合理量级的数据变化，但必须克制、可解释：优先使用“约/左右/从…到…/在…量级”，避免夸张增长、绝对化承诺和无法核实的精确数字；
   - 应体现一条具体优化/改造：说明改造前的问题、采取的做法、结果如何验证（对照基线、统计区间或验证方式）；允许合理创新，但创新必须服务于业务问题，不得为“新”而新；
   - 只输出示范正文，不要自己加“[示范改进（仅作参考）]”标签，前端会统一加一行标签；
   - 控制在 120-350 字，一段话，不要写成完整简历段落或虚构多个项目。
9. 不得把 sample_improvement 的内容写入 summary、advice、original 或 coverage；它只是独立展示的示范，不改变原始事实判断。
""".strip()


def review_messages(context: ResumeContext, payload: ReviewInput,
                    matches: list[MatchedExperience], criteria: list[SkillCriteria],
                    candidate_name: str | None = None) -> list[AIInterviewMessage]:
    def redact(value: str) -> str:
        text = str(value or "")
        if candidate_name:
            text = text.replace(candidate_name, "候选人")
        return text

    material = {
        "resume": {
            "total_pages": context.page_count,
            "pages": [{"page": page, "text": redact(text)} for page, text in sorted(context.pages.items())],
        },
        "jd": redact(payload.jd),
        "company": payload.company,
        "role": payload.role,
        "requirements": redact(payload.requirements),
        "reference_experiences": [
            {"company": match.company, "position": match.position, "round": match.round,
             "source": match.source, "questions": list(match.questions[:20])}
            for match in matches
        ],
    }
    system_parts = [_INSTRUCTIONS]
    for skill in criteria:
        system_parts.append(f"--- 审阅标准：{skill.name}（{skill.id}@{skill.version}，{skill.license}）---\n{skill.prompt}")
    return [
        AIInterviewMessage(role="system", content="\n\n".join(system_parts)),
        AIInterviewMessage(role="user", content="审阅材料：\n" + json.dumps(material, ensure_ascii=False)),
    ]
