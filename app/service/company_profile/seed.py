"""Curated seed aliases for company normalization (B2).

Only names that are either observed in the public corpus or well-known brand /
legal-name variants are seeded. Unknown names are registered as ``pending`` so a
human can review them; subsidiary and business-group entities stay separate unless
a curator explicitly resolves them.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.model.company_profile import CompanyAlias, CompanyAliasType, CompanyAliasStatus, CompanyEntity
from app.service.company_profile.names import normalize_company_key


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def _alias(value: str, alias_type: CompanyAliasType, *,
           status: CompanyAliasStatus = "confirmed", note: str | None = None) -> CompanyAlias:
    return CompanyAlias(
        value=value, normalized=normalize_company_key(value), alias_type=alias_type,
        status=status, merge_policy="same_company", source="seed", note=note,
    )


def _entity(company_id: str, canonical_name: str,
            aliases: list[tuple[str, CompanyAliasType, CompanyAliasStatus]],
            *, status: CompanyAliasStatus = "confirmed",
            merge_policy: str = "same_company",
            parent_company_id: str | None = None,
            brand_names: list[str] | None = None,
            notes: str | None = None) -> CompanyEntity:
    values: dict[str, CompanyAlias] = {
        normalize_company_key(canonical_name): _alias(canonical_name, "full_name")
    }
    for value, alias_type, alias_status in aliases:
        key = normalize_company_key(value)
        if key and key not in values:
            values[key] = _alias(value, alias_type, status=alias_status)
    return CompanyEntity(
        company_id=company_id, canonical_name=canonical_name, aliases=list(values.values()),
        status="confirmed" if status == "confirmed" else "pending",
        merge_policy=merge_policy, parent_company_id=parent_company_id,
        brand_names=brand_names or [], notes=notes,
    )


def seed_entities() -> list[CompanyEntity]:
    """Return the curated registry; callers persist only missing/changed entries."""
    C: CompanyAliasStatus = "confirmed"
    P: CompanyAliasStatus = "pending"
    return [
        _entity("bytedance", "字节跳动", [
            ("字节", "abbreviation", C), ("ByteDance", "english", C),
            ("北京字节跳动", "full_name", C),
            ("字节跳动（中国交易与广告）", "annotation", C),
        ], brand_names=["抖音", "TikTok"], notes="TikTok 作为独立招聘主体保留为单独实体。"),
        _entity("tiktok", "TikTok", [("Tiktok", "english", C)],
                parent_company_id="bytedance", merge_policy="separate_entity",
                notes="字节跳动旗下独立品牌；默认不并入字节跳动画像。"),
        _entity("tencent", "腾讯", [
            ("腾讯科技", "full_name", C), ("腾讯控股", "full_name", P),
            ("Tencent", "english", C),
        ], brand_names=["微信", "QQ"]),
        _entity("tencent-cloud", "腾讯云", [("腾讯云智", "brand", C)],
                parent_company_id="tencent", merge_policy="separate_entity"),
        _entity("meituan", "美团", [("美团点评", "historical", C), ("北京三快在线", "full_name", P)]),
        _entity("jd", "京东", [("京东集团", "full_name", C), ("JD", "english", C)]),
        _entity("baidu", "百度", [("百度在线", "full_name", P), ("Baidu", "english", C)]),
        _entity("kuaishou", "快手", [("快手科技", "full_name", C), ("Kuaishou", "english", C)]),
        _entity("xiaohongshu", "小红书", [("行吟信息科技", "full_name", P)]),
        _entity("huawei", "华为", [
            ("华为技术有限公司", "full_name", C), ("华为科技", "abbreviation", P),
        ]),
        _entity("pinduoduo", "拼多多", [("PDD", "english", C), ("上海寻梦", "full_name", P)]),
        _entity("alibaba", "阿里巴巴", [
            ("阿里", "abbreviation", C), ("阿里巴巴集团", "full_name", C),
            ("Alibaba", "english", C),
        ], brand_names=["淘宝", "天猫", "阿里云"]),
        _entity("didi", "滴滴", [("滴滴出行", "full_name", C), ("小桔科技", "full_name", P)]),
        _entity("antgroup", "蚂蚁集团", [
            ("蚂蚁金服", "historical", C), ("Ant Group", "english", C),
        ], brand_names=["支付宝"]),
        _entity("ctrip", "携程", [("携程旅行", "full_name", C), ("Trip.com", "english", C)]),
        _entity("dewu", "得物", [("毒", "historical", C)]),
        _entity("hundsun", "恒生电子", [("恒生", "abbreviation", C)]),
        _entity("youzan", "有赞", [("有赞科技", "full_name", C)]),
        _entity("anheng", "安恒信息", [("安恒", "abbreviation", C), ("杭州安恒", "full_name", P)]),
        _entity("shopee", "Shopee", [
            ("虾皮Shopee", "full_name", C), ("虾皮", "abbreviation", C), ("Shopee", "english", C),
        ]),
        _entity("moka", "Moka", [("moka", "english", C)]),
        _entity("xiaoduo", "晓多科技", [
            ("晓多", "abbreviation", C), ("成都晓多", "full_name", C), ("晓多科技", "full_name", C),
        ]),
        _entity("yonyou", "用友", [
            ("用友网络", "full_name", C), ("用友软件", "historical", C), ("北京用友", "full_name", P),
        ]),
        _entity("yonyou-finance", "用友金融", [("北京用友金融", "full_name", C)],
                parent_company_id="yonyou", merge_policy="separate_entity",
                notes="金融子公司/招聘主体；默认不并入用友主画像。"),
        _entity("cmb-network", "招银网络科技", [
            ("招银科技", "abbreviation", C), ("招银网络", "abbreviation", C),
        ]),
        _entity("ningmeng", "柠檬微趣", [
            ("柠檬微趣面试", "annotation", C), ("柠檬微趣  面试", "annotation", C),
        ]),
        _entity("haojing", "浩鲸", [("浩鲸科技", "full_name", C), ("浩鲸7.29", "annotation", C)]),
        _entity("shenshi", "深势", [("深势科技", "full_name", C), ("深势 一", "annotation", C)]),
        _entity("ths", "同花顺", [("同花顺安卓", "annotation", C)]),
        _entity("qunar", "去哪儿", [
            ("去哪旅行", "historical", C), ("去哪旅行JAVA", "annotation", C),
            ("去哪儿网", "full_name", C), ("Qunar", "english", C),
        ]),
        _entity("ecoflow", "正浩创新", [("EcoFlow", "english", C), ("正浩创新/EcoFlow", "annotation", C)]),
        _entity("sensetime", "商汤", [("商汤SenseTime", "english", C), ("SenseTime", "english", C)]),
        _entity("huahan", "华汉伟业", [("华汉伟业-c++", "annotation", C)]),
        _entity("lvmeng", "绿盟", [("绿盟科技", "full_name", C), ("绿盟c++", "annotation", C)]),
        _entity("ruanniu", "深圳软牛", [("深圳软牛c++", "annotation", C)]),
        _entity("bilibili", "哔哩哔哩", [("B站", "abbreviation", C), ("bilibili", "english", C)]),
        _entity("dji", "大疆", [("DJI", "english", C), ("大疆创新", "full_name", C)]),
        _entity("amap", "高德", [("高德地图", "full_name", C), ("高德软件", "full_name", P)]),
        _entity("iflytek", "科大讯飞", [("讯飞", "abbreviation", C), ("iFlytek", "english", C)]),
        _entity("netease", "网易", [("网易集团", "full_name", C), ("NetEase", "english", C)]),
        _entity("xiaomi", "小米", [("小米科技", "full_name", C), ("Xiaomi", "english", C)]),
        _entity("bigo", "BIGO", [("Bigo", "english", C), ("BIGO Technology", "english", P)]),
        _entity("deepseek", "DeepSeek", [("deepseek", "english", C), ("深度求索", "full_name", C)]),
        _entity("momenta", "Momenta", [("momenta", "english", C)]),
        _entity("oppo", "OPPO", [("oppo", "english", C)]),
        _entity("tcl", "TCL", [("tcl", "english", C)]),
        _entity("rightcapital", "RightCapital", [
            ("rightcapital", "english", C), ("rightcapital1h", "annotation", C),
        ]),
        _entity("xtransfer", "XTransfer", [("xtransfer", "english", C)]),
        _entity("cvte", "CVTE", [("CVTE，应用软件", "annotation", C), ("视源股份", "full_name", C)]),
        _entity("4399", "4399", [("4399游戏", "full_name", C)]),
    ]


def seed_entity_by_id() -> dict[str, CompanyEntity]:
    return {entity.company_id: entity for entity in seed_entities()}
