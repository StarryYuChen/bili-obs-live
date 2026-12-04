from __future__ import annotations

from dataclasses import dataclass

BRONZE = "bronze"
SILVER = "silver"
GOLD = "gold"
HIDDEN = "hidden"

TIER_LABEL = {BRONZE: "青铜", SILVER: "白银", GOLD: "黄金", HIDDEN: "隐藏"}
TIER_COLOR = {BRONZE: "#b7794b", SILVER: "#94a3b8", GOLD: "#fbbf24", HIDDEN: "#a78bfa"}


@dataclass(frozen=True, slots=True)
class AchievementDef:
    key: str
    name: str
    description: str
    category: str
    tier: str
    hidden: bool = False
    repeatable: bool = False


ACHIEVEMENTS: tuple[AchievementDef, ...] = (
    AchievementDef("first_live", "麦克风测试", "完成第 1 场直播。", "生涯里程碑", BRONZE),
    AchievementDef("single_4h", "铁人直播", "单场直播满 4 小时。", "生涯里程碑", SILVER),
    AchievementDef("single_8h", "马拉松主播", "单场直播满 8 小时。", "生涯里程碑", GOLD),
    AchievementDef("total_10h", "老兵不死", "累计直播满 10 小时。", "生涯里程碑", BRONZE),
    AchievementDef("total_50h", "直播老兵", "累计直播满 50 小时。", "生涯里程碑", SILVER),
    AchievementDef("total_100h", "百小时传说", "累计直播满 100 小时。", "生涯里程碑", GOLD),
    AchievementDef("peak_10", "高能时刻", "单场最高高能人数达到 10。", "生涯里程碑", BRONZE),
    AchievementDef("peak_50", "人气上升", "单场最高高能人数达到 50。", "生涯里程碑", SILVER),
    AchievementDef("peak_100", "百人高能", "单场最高高能人数达到 100。", "生涯里程碑", GOLD),
    AchievementDef(
        "mute_5min",
        "哑剧大师",
        "推流中麦克风持续静音超过 5 分钟。",
        "OBS 黑历史与硬核质量",
        HIDDEN,
        True,
        True,
    ),
    AchievementDef(
        "smooth_2h", "丝滑如德芙", "连续推流满 2 小时且零丢帧。", "OBS 黑历史与硬核质量", GOLD
    ),
    AchievementDef(
        "drop_10",
        "PPT 放映员",
        "单场峰值丢帧率超过 10%。",
        "OBS 黑历史与硬核质量",
        BRONZE,
        False,
        True,
    ),
    AchievementDef(
        "short_3min",
        "光速下播",
        "开播不足 3 分钟就手动下播。",
        "OBS 黑历史与硬核质量",
        BRONZE,
        False,
        True,
    ),
    AchievementDef(
        "question_burst",
        "满屏问号",
        "5 秒内弹幕出现至少 8 个问号。",
        "直播间互动与下饭",
        BRONZE,
        False,
        True,
    ),
    AchievementDef(
        "silent_30min",
        "单口相声艺术家",
        "连续 30 分钟零弹幕仍坚持播完。",
        "直播间互动与下饭",
        SILVER,
    ),
    AchievementDef(
        "self_20", "自言自语", "通过快捷发弹幕累计发送 20 条。", "直播间互动与下饭", BRONZE
    ),
    AchievementDef(
        "haha_50", "草生一片", "单场弹幕含“哈哈”或“草”超过 50 次。", "直播间互动与下饭", BRONZE
    ),
    AchievementDef(
        "night_3_5", "午夜电台", "凌晨 3:00–5:00 仍在开播。", "作息与彩蛋", HIDDEN, True
    ),
    AchievementDef(
        "comeback_14d", "鸽王的救赎", "距上次开播超过 14 天后再次开播。", "作息与彩蛋", HIDDEN, True
    ),
    AchievementDef(
        "lock_toggle_5",
        "强迫症晚期",
        "30 秒内切换悬浮窗穿透锁定超过 5 次。",
        "作息与彩蛋",
        HIDDEN,
        True,
        True,
    ),
    AchievementDef(
        "memory_miser", "内存守财奴", "累计直播满 10 小时。", "作息与彩蛋", HIDDEN, True
    ),
)

ACHIEVEMENT_BY_KEY = {item.key: item for item in ACHIEVEMENTS}
CATEGORIES = (
    "生涯里程碑",
    "OBS 黑历史与硬核质量",
    "直播间互动与下饭",
    "作息与彩蛋",
)
