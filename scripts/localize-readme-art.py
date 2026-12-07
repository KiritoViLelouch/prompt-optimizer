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
    <linearGradient id="edge"><stop stop-color="{BRAND['sky']}"/><stop offset="1" stop-color="{BRAND['violet']}"/></linearGradient>
  </defs>
  <rect x="1" y="1" width="398" height="126" rx="20" fill="{BRAND['midnight']}" stroke="url(#edge)"/>
  <rect x="125" y="17" width="150" height="67" rx="12" fill="{BRAND['card']}"/>
  <path d="M125 24v50m150-50v50" stroke="{BRAND['hover']}"/>
  <rect x="56" y="25" width="11" height="20" rx="5" fill="none" stroke="{BRAND['muted']}" stroke-width="2"/>
  <path d="M52 40a10 10 0 0 0 20 0m-10 10v6" fill="none" stroke="{BRAND['muted']}" stroke-width="2"/>
  <circle cx="200" cy="40" r="17" fill="{BRAND['midnight']}" stroke="url(#edge)"/>
  <path d="m191 35 7 5-7 5m9 0h8m0-14v7m-4-3h8" fill="none" stroke="{BRAND['lavender']}" stroke-width="2" stroke-linecap="round"/>
  <circle cx="338" cy="40" r="9" fill="none" stroke="{BRAND['lavender']}" stroke-width="2"/>
  <circle cx="338" cy="40" r="3" fill="{BRAND['lavender']}"/>
  <path d="M338 27v4m0 18v4m-13-13h4m18 0h4m-22-9 3 3m12 12 3 3m0-18-3 3m-12 12-3 3" stroke="{BRAND['lavender']}" stroke-width="2"/>
  <g text-anchor="middle" font-family="system-ui, 'Segoe UI', sans-serif" font-size="17" font-weight="650">
    <text x="62" y="74" fill="{BRAND['muted']}">{text('voice')}</text>
    <text x="200" y="74" fill="{BRAND['snow']}">{text('optimize')}</text>
    <text x="338" y="74" fill="{BRAND['snow']}">{text('settings')}</text>
  </g>
  <text x="200" y="108" fill="{BRAND['muted']}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="14">{caption}</text>
</svg>
""")
