"""Check the desktop catalog, README section parity and localized SVG references."""

import ast
from pathlib import Path
import re
from string import Formatter
import sys
from urllib.parse import unquote
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui_strings import STRINGS

CJK = re.compile(r"[\u3400-\u9fff]")
SECTIONS = (
    ("Features", "功能"), ("Quick Start", "快速上手"), ("How It Works", "工作原理"),
    ("Models & Configuration", "模型与配置"), ("Privacy & Security", "隐私与安全"),
    ("Documentation", "文档"), ("Contributing", "贡献"), ("License", "许可"),
)


def format_fields(value):
    return {name for _, name, _, _ in Formatter().parse(value) if name}


for key, languages in STRINGS.items():
    assert len(languages) == 2 and all(languages), key
    # A numeric counter such as "{count} / {limit}" is identical in both locales.
    literals = "".join(literal for literal, *_ in Formatter().parse(languages[0]))
    symbolic = languages[0] == languages[1] and not any(char.isalpha() for char in literals)
    assert not CJK.search(languages[0]) and (CJK.search(languages[1]) or symbolic), key
    assert format_fields(languages[0]) == format_fields(languages[1]), key

tree = ast.parse((ROOT / "src/prompt_optimizer_clipboard.py").read_text(encoding="utf-8"))
for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
    if isinstance(call.func, ast.Name) and call.func.id in ("tr", "local") and call.args:
        key = call.args[0]
        if isinstance(key, ast.Constant):
            assert key.value in STRINGS, (call.lineno, key.value)

for index, (name, language, forbidden) in enumerate((
    ("README.md", "en", "zh-CN"),
    ("README.zh-CN.md", "zh-CN", "en"),
)):
    markdown = (ROOT / name).read_text(encoding="utf-8")
    chapters = re.findall(r"^## (.*)$", markdown, re.M)
    assert chapters == [pair[index] for pair in SECTIONS], (name, chapters)
    if language == "en":
        assert not CJK.search(markdown.replace("[简体中文](README.zh-CN.md)", "")), name
        assert "[简体中文](README.zh-CN.md)" in markdown
    else:
        assert "[English](README.md)" in markdown
    refs = re.findall(r'(?:src|srcset)="(assets/readme/[^"]+)"', markdown)
    assert refs, name
    seen = set()
    for reference in refs:
        target = ROOT / unquote(reference)
        assert target.is_file(), (name, reference)
        assert f"/{forbidden}/" not in reference, (name, reference)
        assert target.suffix == ".svg", (name, "visual review needed for raster asset", reference)
        root = ElementTree.parse(target).getroot()
        text = " ".join(item.text or "" for item in root.iter()
                        if item.tag.rpartition("}")[2] in ("title", "desc", "text"))
        if "/shared/" in reference:
            assert not text or text.strip() == "Windows Python 3.10+", (reference, text)
        elif language == "zh-CN":
            assert CJK.search(text), reference
            for label in ("Workflow Illustration", "Optimize", "Copy", "Replace", "Multi-model"):
                assert label not in text, (reference, label)
        else:
            assert not CJK.search(text), reference
        seen.add(target.name)
    assert {"capsule.svg", "workflow.svg", "workflow-compact.svg", "banner-dark.svg", "banner-light.svg"} <= seen

print(f"PASS {len(STRINGS)} bilingual desktop keys, 8 mirrored sections, local SVG references and language boundaries")
