"""从明确列出的源码、界面和合成样本生成单文件演示，避免打包工作区的其他数据。"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
import studio

MODULES = ["logpilot", "log_formats", "ecs_mapping", "quality", "mapping_task", "revision", "studio"]
EXAMPLES = [
    "vendor_profiles.json", "quality.txt", "quality_gold.json", "quality_inverted.json",
    "flowlab.csv", "mixed.txt", "vendors.txt", "onboarding/dev.txt", "onboarding/manual.json",
    "onboarding/codex_example.json", "onboarding/holdout.txt", "onboarding/holdout_gold.json",
    "revision/seed.json", "revision/final.txt", "revision/final_gold.json",
]
ASSETS = ([name + ".py" for name in MODULES] + ["studio_ui/studio.js", "studio_ui/studio.css"]
          + ["examples/" + name for name in EXAMPLES])


def notebook():
    # 源码以文本存放，便于审阅。临时目录与已有导入的模块在加载后隔离。
    files = {name: (ROOT / name).read_text(encoding="utf-8") for name in ASSETS}
    intro = """# LogPilot Studio　|　安全运营工作台

在 Google Colab 使用 CPU，选择「运行时 → 全部运行」。无需密钥、克隆仓库或安装包。下方第一格包含可展开查看的 Python 源码、网页与合成数据，第二格显示工作台。上传的文本会交给当前运行时，请只用合成日志。

**用三步展示一次质量回退**

1. 打开「质量评估」，对比放行与拒绝反转前后的告警源。两边总数一致，但一个源误报、另一个源漏报。
2. 在「Agent 工作台」选择最多 1 轮，点击运行修订，观察为何必须转人工。再用 2 轮验证纠错效果。
3. 在「审计中心」记录意见并导出 JSON。页面刷新会清空记录，任何选择都不会发布规则。

默认由本地规则修订。想让 Codex 起草映射，可到「AI 映射助手」下载任务，把返回的 JSON 粘回页面复核。"""
    load = """#@title 1 · 准备嵌入式源码和合成样本
import importlib, sys, tempfile
from pathlib import Path
_lp_files = """ + json.dumps(files, ensure_ascii=False, indent=1) + """
_lp_temp = tempfile.TemporaryDirectory(prefix="logpilot-studio-")
_lp_dir = Path(_lp_temp.name)
for _path, _source in _lp_files.items():
    (_lp_dir / _path).parent.mkdir(parents=True, exist_ok=True)
    (_lp_dir / _path).write_text(_source, encoding="utf-8")

def _load_studio():
    names = [Path(name).stem for name in _lp_files if name.endswith(".py")]
    saved = {k: sys.modules.pop(k) for k in names if k in sys.modules}
    sys.path.insert(0, str(_lp_dir))
    try:
        return importlib.import_module("studio")
    finally:
        sys.path.pop(0)
        for key in names:
            sys.modules.pop(key, None)
        sys.modules.update(saved)

_lp = _load_studio()
assert _lp.quality_scenario(None)["passed"]
print("已载入 LogPilot Studio，固定标注基线验证通过。")
"""
    launch = """#@title 2 · 启动工作台
try:
    from google.colab import output
except ImportError:
    from IPython.display import HTML, display
    print("当前环境未提供 Colab 回调，使用预置样本离线回放。")
    display(HTML(_lp.page("offline")))
else:
    _lp.show_colab()
"""
    def code(name, text):
        return dict(cell_type="code", metadata={"cellView": "form"}, id=name, execution_count=None,
                    outputs=[], source=text.splitlines(True))

    return dict(nbformat=4, nbformat_minor=5,
                metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"},
                          "colab": {"name": "LogPilot_Studio.ipynb"}},
                cells=[dict(cell_type="markdown", metadata={}, id="guide", source=intro.splitlines(True)),
                       code("setup", load), code("display", launch)])


def build(out):
    out.mkdir(exist_ok=True, parents=True)
    (out / "LogPilot_Studio.html").write_text(studio.page("offline"), encoding="utf-8")
    (out / "LogPilot_Studio.ipynb").write_text(json.dumps(notebook(), indent=1, ensure_ascii=False) + "\n",
                                                encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="导出离线回放和 Colab 工作台")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    build(parser.parse_args().out)
