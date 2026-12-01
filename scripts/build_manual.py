"""Render the offline HTML manual from its Markdown source."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def render():
    import markdown
    source = (ROOT / 'docs/操作手册.md').read_text(encoding='utf-8')
    renderer = markdown.Markdown(extensions=['toc', 'fenced_code', 'tables'], extension_configs={'toc': {'toc_depth': '2-3'}})
    body = renderer.convert(source)
    document = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>僵毁信息查询 · 操作手册</title>
<style>
:root{color-scheme:light;--green:#356b55;--ink:#26332d;--muted:#64736b}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f1f4f2;color:var(--ink);font:16px/1.85 "Microsoft YaHei UI","Microsoft YaHei",sans-serif}
header{background:linear-gradient(120deg,#234a39,#477e63);color:white;padding:34px max(24px,calc((100vw - 1140px)/2));}header p{margin:8px 0 0;color:#dcebe2}header strong{font-size:25px;letter-spacing:1px}
.layout{max-width:1180px;display:grid;grid-template-columns:250px minmax(0,1fr);gap:24px;margin:26px auto;padding:0 20px}nav{position:sticky;top:20px;max-height:calc(100vh - 40px);overflow-y:auto;align-self:start;background:white;border:1px solid #d3ddd6;border-radius:12px;padding:20px;font-size:14px}nav>strong{color:var(--green)}nav ul{list-style:none;margin:8px 0;padding:0}nav ul ul{padding-left:12px;font-size:13px}nav li{margin:7px 0}a{color:var(--green);text-decoration:none}a:hover{text-decoration:underline}
main{background:white;border:1px solid #d3ddd6;border-radius:14px;padding:28px 34px;min-width:0}h1{font-size:27px;line-height:1.5;margin-top:0}h2{border-top:1px solid #e1e8e3;padding-top:25px;margin-top:34px;font-size:22px;color:#234a39;scroll-margin-top:20px}h3{font-size:17px;color:var(--green);margin-top:26px;scroll-margin-top:20px}p{margin:12px 0}li{margin:9px 0}code{background:#eef4f0;padding:2px 5px;border-radius:4px;overflow-wrap:anywhere;font-size:.94em}strong{color:#234a39}header strong{color:white}main>ol:first-of-type{background:#e9f3ed;padding:15px 22px 15px 42px;border-radius:10px}main>p:first-of-type{color:var(--muted);font-size:14px}footer{max-width:1180px;margin:20px auto;padding:0 20px 28px;color:var(--muted);font-size:13px}
@media(max-width:860px){.layout{grid-template-columns:1fr}nav{position:static}main{padding:22px}header{padding:25px 22px}}@media print{header,nav,footer{display:none}.layout{display:block;margin:0;padding:0}main{border:0;padding:0}body{background:white;font-size:11pt}h2,h3{break-after:avoid}a{color:inherit}}
</style></head><body>
<header><strong>僵毁信息查询</strong><p>离线操作手册 · 解压启动 / 选择游戏目录自动扫描 / 查询与更新</p></header>
<div class="layout"><nav aria-label="目录"><strong>操作目录</strong>__TOC__</nav><main>__BODY__</main></div>
<footer>本手册随 Windows 64 位免安装版提供，可离线阅读，也可使用浏览器打印功能保存为 PDF。</footer>
</body></html>'''.replace('__TOC__', renderer.toc).replace('__BODY__', body)
    destination = ROOT / 'docs/操作手册.html'
    destination.write_text(document, encoding='utf-8', newline='\n')
    print('Rendered manual:', destination)
    return destination


if __name__ == '__main__':
    render()
