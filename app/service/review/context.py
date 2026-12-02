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
   "severity":"high|medium|low","source":"skill|jd|own_experience|plaza|review"}]}
规则：
1. 每条 original 必须逐字引用简历中的连续原句（不超过 160 字），用于定位；找不到依据就不要写。
2. advice 只给改法（一个句式、一个补充方向），不要重写整段，不要编造公司、数字、职责或成果。
3. 按影响从大到小排序，合并重复建议，最多 20 条。
4. 有 JD 时逐条对照覆盖（source=jd）；有面经时把高频考点作为额外要求（source=own_experience 或 plaza）。
5. 审阅要求（requirements）是用户偏好，照做但不得违反以上规则。
6. summary.verdict 只写文字结论，不要打分。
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
