"""Generate locale variants from the same SVG geometry and desktop action labels."""

from pathlib import Path
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui_design import BRAND
from ui_strings import translate

ASSETS = ROOT / "assets/readme"
WORKFLOW = {
    "Workflow Illustration. An example draft is optimized into parallel candidates with Copy and Replace actions.":
        "工作流示意。草稿经并行改写产生候选，每条都可复制或替换。",
    "Workflow Illustration": "工作流示意",
    "Example draft and rewritten prompts": "虚构的草稿及改写示例",
    "Draft": "草稿",
    "review the release notes …": "看看发布说明……",
    "Optimize": translate("zh-CN", "optimize"),
    "Parallel candidates": "并行候选",
    "Concise / Model A": "精简 · 模型 A",
    "Review the release notes and flag": "审阅发布说明，",
    "unclear changes before publication.": "在发布前标出表述含糊的变更。",
    "Copy": translate("zh-CN", "copy"),
    "Replace": translate("zh-CN", "replace"),
    "Detailed / Model B": "详细 · 模型 B",
    "Group changes by impact.": "按影响程度归类变更。",
    "Flag unclear wording and suggest edits.": "标出含糊表述并给出修改建议。",
}


def write(relative, value):
    file = ASSETS / relative
    if "--check" in sys.argv:
        if file.read_text(encoding="utf-8") != value:
            raise SystemExit(f"Out of date: {relative}")
    else:
        file.write_text(value, encoding="utf-8")


for name in ("workflow.svg", "workflow-compact.svg"):
    svg = (ASSETS / "en" / name).read_text(encoding="utf-8")
    for text, value in WORKFLOW.items():
        svg = svg.replace(f">{escape(text)}<", f">{escape(value)}<")
    write(f"zh-CN/{name}", svg)

badge = (ASSETS / "en/badge-project.svg").read_text(encoding="utf-8")
write("zh-CN/badge-project.svg", badge.replace("Multi-model and MIT", "支持多个模型与 MIT").replace("Multi-model", "多模型"))

for language in ("en", "zh-CN"):
    def text(key):
        return escape(translate(language, key))

    title = "Capsule illustration" if language == "en" else "浮动胶囊示意"
    caption = ("Voice input is unavailable" if language == "en" else "当前无法使用语音输入")
    write(f"{language}/capsule.svg", f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="128" viewBox="0 0 400 128" role="img" aria-labelledby="title">
  <title id="title">{title}</title>
  <defs>
    <linearGradient id="edge"><stop stop-color="{BRAND['sky']}"/><stop offset=".5" stop-color="{BRAND['edge_mid']}"/><stop offset="1" stop-color="{BRAND['violet']}"/></linearGradient>
    <linearGradient id="shell" x2="0" y2="1"><stop stop-color="{BRAND['capsule_top']}"/><stop offset="1" stop-color="{BRAND['midnight']}"/></linearGradient>
    <linearGradient id="inner" x2="1" y2="1"><stop stop-color="{BRAND['card']}"/><stop offset="1" stop-color="{BRAND['deep_violet']}"/></linearGradient>
  </defs>
  <rect x="11" y="15" width="378" height="83" rx="42" fill="{BRAND['midnight']}"/>
  <rect x="17" y="20" width="366" height="72" rx="36" fill="none" stroke="url(#edge)" stroke-width="8" opacity=".15"/>
  <rect x="17" y="20" width="366" height="72" rx="36" fill="url(#shell)" stroke="url(#edge)" stroke-width="2.5"/>
  <path d="M90 38v36m220-36v36" stroke="#596882"/>
  <rect x="103" y="30" width="194" height="52" rx="26" fill="url(#inner)" stroke="{BRAND['capsule_rim']}" stroke-width="1.5"/>
  <g transform="translate(42 40) scale(1.4)" fill="none" stroke="{BRAND['icon_disabled']}" stroke-width="1.65" stroke-linecap="round">
    <rect x="8" y="1" width="8" height="13" rx="4"/>
    <path d="M4.7 9v2a7.3 7.3 0 0 0 14.6 0V9M12 18.3v4m-4 0h8"/>
  </g>
  <g transform="translate({143 if language == 'en' else 155} 39) scale(1.4)" fill="none" stroke="{BRAND['snow']}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
    <rect x="2.8" y="4.7" width="18" height="17.2" rx="4.2" stroke="url(#edge)"/>
    <path d="m6.6 10 5.2 4-5.2 4m6.9 0h3.7"/>
    <path d="m18.8 .35 1.5 3.9 3.7 1.65-3.7 1.7-1.5 3.8-1.55-3.8-3.75-1.7 3.75-1.65z" fill="{BRAND['lavender']}" stroke="none"/>
  </g>
  <g transform="translate(330 39) scale(1.45)" fill="none" stroke="{BRAND['icon']}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">
    <path d="M9 2.5h6l1.6 2.7 3.1 1.2 1.9 4.5-1.1 2.8-1.1 3.2-4 2.4-2.9-.5-3.2.8-4.4-2.6-1.3-3.4-1-2.8L4.8 6.4l3-1.2z"/>
    <circle cx="12" cy="11.5" r="3.5"/>
  </g>
  <text x="{184 if language == 'en' else 196}" y="64" fill="{BRAND['snow']}" font-family="system-ui, 'Segoe UI', sans-serif" font-size="22" font-weight="700">{text('optimize')}</text>
  <text x="200" y="115" fill="{BRAND['muted']}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="13">{caption}</text>
</svg>
""")
