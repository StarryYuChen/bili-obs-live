from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .store import CareerSummary, SessionRecord

CSS = """
body{font-family:Segoe UI,"Microsoft YaHei",sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:28px}
.wrap{max-width:900px;margin:0 auto}
h1{font-size:26px;margin:0 0 6px}h2{font-size:17px;margin:26px 0 10px;color:#7dd3fc}
.muted{color:#94a3b8}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}
.card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:12px}
.k{font-size:12px;color:#94a3b8}.v{font-size:20px;font-weight:700;color:#f8fafc}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #334155;text-align:left}
.record{background:#422006;border:1px solid #f59e0b;color:#fde68a;padding:10px;border-radius:8px;margin:12px 0}
"""


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours} 小时 {minutes} 分 {secs} 秒"


def _stamp(record: SessionRecord) -> str:
    return datetime.fromtimestamp(record.started_at).strftime("%Y%m%d-%H%M")


def write_session_reports(record: SessionRecord, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    base = f"session-{_stamp(record)}-{record.id}"
    markdown_path = directory / f"{base}.md"
    html_path = directory / f"{base}.html"
    top = (
        "\n".join(
            f"{index}. {phrase} × {count}"
            for index, (phrase, count) in enumerate(record.top_phrases.items(), start=1)
        )
        or "暂无"
    )
    records = "、".join(record.record_fields) or "无"
    markdown = f"""# 直播复盘 · {record.title or "未命名直播"}

- 时间：{record.when}
- 分区：{record.area_name or "未记录"}
- 时长：{format_duration(record.duration_seconds)}
- 最高高能：{record.peak_online}
- 弹幕总数：{record.danmaku_count}
- 活跃发言 UID：{record.active_uid_count}
- 礼物：{record.gift_count} 件，{record.gift_value:.0f} 金瓜子（约 ¥{record.gift_rmb:.2f}）
- SC：{record.sc_count} 条，价值 ¥{record.sc_value:.2f}
- 礼物/SC 合计：¥{record.total_rmb:.2f}
- OBS 平均码率：{record.obs_avg_bitrate:.0f} kbps
- OBS 平均 FPS：{record.obs_avg_fps:.1f}
- 累计丢帧：{record.obs_dropped_frames}
- 峰值丢帧率：{record.obs_peak_drop_rate:.2f}%
- 个人纪录：{records}

## 高频弹幕短语 Top 10

{top}

## 说明

本报告由 BiliOBSLive 本地生成，仅保存在本机 `reports` 目录，不会自动上传。
"""
    markdown_path.write_text(markdown, encoding="utf-8")

    def card(label: str, value: str) -> str:
        return f'<div class="card"><div class="k">{html.escape(label)}</div><div class="v">{html.escape(value)}</div></div>'

    record_block = (
        f'<div class="record">刷新个人纪录：{html.escape("、".join(record.record_fields))}</div>'
        if record.record_fields
        else ""
    )
    top_rows = (
        "".join(
            f"<tr><td>{index}</td><td>{html.escape(phrase)}</td><td>{count}</td></tr>"
            for index, (phrase, count) in enumerate(record.top_phrases.items(), start=1)
        )
        or '<tr><td colspan="3" class="muted">暂无</td></tr>'
    )
    document = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>直播复盘 · {html.escape(record.title or "未命名直播")}</title>
<style>{CSS}</style><body><div class="wrap">
<h1>直播复盘</h1><div class="muted">{html.escape(record.when)} · {html.escape(record.area_name or "未记录")}</div>
{record_block}
<div class="grid" style="margin-top:16px">
{card("时长", format_duration(record.duration_seconds))}
{card("最高高能", str(record.peak_online))}
{card("弹幕总数", str(record.danmaku_count))}
{card("活跃 UID", str(record.active_uid_count))}
{card("礼物/SC 收入", f"¥{record.total_rmb:.2f}")}
{card("平均码率", f"{record.obs_avg_bitrate:.0f} kbps")}
{card("平均 FPS", f"{record.obs_avg_fps:.1f}")}
{card("丢帧/峰值", f"{record.obs_dropped_frames} / {record.obs_peak_drop_rate:.2f}%")}
</div>
<h2>高频弹幕短语 Top 10</h2><table><tr><th>#</th><th>短语</th><th>次数</th></tr>{top_rows}</table>
<h2>隐私说明</h2><p class="muted">本报告仅在本机 reports 目录生成，不会自动上传；请勿将含有个人信息或未公开数据的报告公开分享。</p>
</div></body></html>"""
    html_path.write_text(document, encoding="utf-8")
    return markdown_path, html_path


def write_career_report(
    summary: CareerSummary,
    sessions: list[SessionRecord],
    path: Path,
    *,
    title: str,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = "".join(
        f"<tr><td>{html.escape(item.when)}</td><td>{html.escape(item.title or '未命名')}</td>"
        f"<td>{format_duration(item.duration_seconds)}</td><td>{item.peak_online}</td>"
        f"<td>{item.danmaku_count}</td><td>¥{item.total_rmb:.2f}</td></tr>"
        for item in sessions
    )
    scope = "主播生涯总计" if summary.scope == "career" else "仅本程序记录"
    document = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{CSS}</style><body><div class="wrap"><h1>{html.escape(title)}</h1>
<div class="muted">口径：{scope} · 首播：{html.escape(summary.first_live_date or "未设置")} · 第 {summary.days_since_first} 天</div>
<div class="grid" style="margin-top:16px">
<div class="card"><div class="k">总场次</div><div class="v">{summary.session_count}</div></div>
<div class="card"><div class="k">总时长</div><div class="v">{format_duration(summary.duration_seconds)}</div></div>
<div class="card"><div class="k">最高高能</div><div class="v">{summary.max_online}</div></div>
<div class="card"><div class="k">累计弹幕</div><div class="v">{summary.danmaku_count}</div></div>
<div class="card"><div class="k">礼物/SC 收入</div><div class="v">¥{summary.gift_value:.2f}</div></div>
</div><h2>历史场次</h2><table><tr><th>时间</th><th>标题</th><th>时长</th><th>高能</th><th>弹幕</th><th>礼物</th></tr>{rows}</table>
<h2>说明</h2><p class="muted">本报告由 BiliOBSLive 本地生成，仅包含本地统计文本，不上传音频或个人凭证。</p>
</div></body></html>"""
    path.write_text(document, encoding="utf-8")
    return path
