"""Focused native UI checks; update scans are stubbed and never touch the game."""
import sys
import time
import traceback
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tkinter as tk
from tkinter import font as tkfont
from desktop_app import Application, detail_modules, detail_text, format_update_notice


RECIPE = {
    'id': 'test:storage', 'nameZh': '加固木制储物箱', 'nameEn': 'Reinforced Wooden Storage Crate',
    'source': '布局测试 · 演示数据', 'category': '木工', 'sourceContext': {'branch': '42'},
    'sourcePath': 'DO_NOT_DISPLAY_SOURCE_PATH',
    'inputs': [
        {'count': 3, 'nameZh': '木板', 'nameEn': 'Plank'},
        {'count': 2, 'alternatives': [
            {'nameZh': '钉子', 'quantityMultiplier': 2},
            {'nameZh': '螺钉', 'quantityMultiplier': 0.5}]},
        {'count': 1, 'nameZh': '锤子', 'nameEn': 'Hammer', 'isTool': True,
         'flags': ['工具保持可用状态'], 'tagDetails': [
             {'nameZh': '敲击工具', 'members': [{'nameZh': '木锤'}, {'nameZh': '圆头锤'}]}]}],
    'outputs': [{'count': 1, 'nameZh': '储物箱', 'nameEn': 'Storage Crate'}],
    'workstations': [{'nameZh': '木工台', 'nameEn': 'Carpentry Workbench'}],
    'craftLocations': [{'nameZh': '制作台附近'}]
}
VEHICLE_RECIPE = {
    'nameZh': '拆解 87 Toyota MR2 装甲', 'nameEn': 'Dismantle 87 Toyota MR2 Armor',
    'source': '布局测试 · 演示数据',
    'inputs': [{'count': 1, 'alternatives': [
        {'nameZh': '87款丰田MR2前挡风玻璃装甲', 'nameEn': '87 Toyota MR2 Windshield Armor'},
        {'nameZh': '87款丰田MR2前窗装甲', 'nameEn': '87 Toyota MR2 Window Armor'},
        {'nameZh': '87款丰田MR2后挡风玻璃装甲', 'nameEn': '87 Toyota MR2 Rear Windshield Armor'},
        {'nameZh': '87款丰田MR2前防撞护栏', 'nameEn': '87 Toyota MR2 Front Bullbar'},
        {'nameZh': '87款丰田MR2加固前保险杠', 'nameEn': '87 Toyota MR2 Reinforced Front Bumper'}]}],
    'outputs': [{'count': 5, 'nameZh': '废金属', 'nameEn': 'Scrap Metal'}]
}
CROP = {
    'id': 'LemonGrass', 'nameZh': '柠檬草', 'nameEn': 'Lemongrass',
    'source': '布局测试 · 演示数据', 'sourcePath': 'DO_NOT_DISPLAY_SOURCE_PATH',
    'growth': {'matureDays': 6, 'harvestDays': 8.33333333, 'fullGrownDays': 10},
    'water': {'initial': 0, 'growthMinimum': 35, 'maximum': None},
    'sowMonth': [3, 4, 5], 'bestMonth': [3, 4], 'riskMonths': [7, 8], 'badMonths': [12, 1, 2],
    'medicinalEffects': [{
        'nameZh': '降低食物不适', 'nameEn': 'Reduces food sickness',
        'usageZh': '食用；具体效果随份量及游戏逻辑变化',
        'usageEn': 'Consume; effect depends on portion and game logic',
        'limitsZh': '脚本数值不是恢复百分比；不代表通用解毒或治疗僵尸感染。',
        'attributes': [{'nameZh': '降低食物不适', 'property': 'foodsicknesschange', 'value': -12.0}]}],
    'diseases': [{'nameZh': name, 'treatmentZh': treatment} for name, treatment in (
        ('霉病', '使用牛奶喷剂'), ('蚜虫', '使用蚜虫喷剂'), ('蝇害', '使用香烟喷剂'), ('蛞蝓', '使用驱蛞蝓剂'))],
    'uses': [{'nameZh': '制作相关食品'}, {'nameZh': '将种子装入小袋'}]
}


def widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from widgets(child)


def label_texts(widget):
    result = []
    for child in widgets(widget):
        if child.winfo_class() in ('Label', 'TLabel'):
            result.append(str(child.cget('text')))
    return result


def check_models():
    assert format_update_notice('recipes', {'addedRecipes': 4, 'modifiedRecipes': 2, 'removedRecipes': 1, 'recipeCount': 11}) == '本次配方更新：新增 4 条，修改 2 条，删除 1 条；当前共 11 条'
    assert format_update_notice('crops', {'stats': {'crops': 78}, 'diff': {'added': 2, 'changed': 1, 'removed': 0}}) == '本次种植更新：当前 78 种；源文件新增 2、修改 1、删除 0 个'
    recipe = detail_modules('recipes', RECIPE)
    assert [module['title'] for module in recipe] == ['配方概况', '材料与工具', '产出', '制作条件']
    material_group, tool_group = recipe[1]['groups']
    assert len(material_group[1]) == 2 and len(tool_group[1]) == 1
    assert material_group[1][1]['title'] == '任选其一 · 2 种材料'
    assert material_group[1][1]['choices'] == [
        {'quantity': '4', 'name': '钉子', 'secondary': ''},
        {'quantity': '1', 'name': '螺钉', 'secondary': ''}]
    assert tool_group[1][0]['notes'] == ['制作后保留', '条件：工具保持可用状态', '可用示例：木锤；圆头锤']
    small_amount = detail_modules('recipes', {'outputs': [{'nameZh': '微量材料', 'count': 0.0001}]})
    assert small_amount[2]['items'][0]['title'] == '0.0001 × 微量材料'
    vehicle = detail_modules('recipes', VEHICLE_RECIPE)[1]['groups'][0][1][0]
    assert vehicle['title'] == '任选其一 · 5 种材料'
    assert [choice['quantity'] for choice in vehicle['choices']] == ['1'] * 5
    assert [choice['name'] for choice in vehicle['choices']] == [choice['nameZh'] for choice in VEHICLE_RECIPE['inputs'][0]['alternatives']]
    copied = detail_text('recipes', VEHICLE_RECIPE)
    assert ' 或 ' not in copied and copied.count('  ×1  ') == 5
    for candidate in VEHICLE_RECIPE['inputs'][0]['alternatives']:
        assert candidate['nameZh'] in copied and candidate['nameEn'] in copied
    fallback = detail_modules('recipes', {'inputs': [{'count': 1, 'alternatives': [
        {'id': 'Base.Unknown'}, {'nameEn': 'Wood or Steel Bracket'}]}]})[1]['groups'][0][1][0]
    assert fallback['choices'][0]['name'] == 'Base.Unknown'
    assert fallback['choices'][1]['name'] == 'Wood or Steel Bracket'
    tags = detail_modules('recipes', {'inputs': [{'count': 2, 'isTool': True,
        'tagDetails': [{'nameZh': '锤类工具'}, {'nameEn': 'Mallet'}]}]})[1]['groups'][1][1][0]
    assert tags['title'] == '任选其一 · 2 种工具'
    assert [choice['quantity'] for choice in tags['choices']] == ['2', '2']
    crop = detail_modules('crops', CROP)
    assert [module['title'] for module in crop] == ['生长周期', '播种与水分', '药用作用', '病害与治疗', '用途']
    assert crop[0]['metrics'][1] == ('预计收获', '8.33')
    assert crop[1]['row_groups'][0][1][0] == ('适播月份', '3、4、5 月')
    assert crop[1]['row_groups'][1][1] == [('初始水分', '0'), ('生长下限', '35'), ('最高水分', '未声明')]
    assert crop[1]['month_tags'] == [['3月', '4月', '5月'], ['3月', '4月'], ['7月', '8月'], ['12月', '1月', '2月']]
    assert detail_modules('crops', {})[1]['month_tags'] == [['未声明']] * 4
    assert detail_modules('crops', {'sowMonth': '由 MOD 动态决定'})[1]['month_tags'][0] == ['由 MOD 动态决定']
    assert crop[2]['items'][0]['attributes'] == ['降低食物不适：-12']
    for kind, value in (('recipes', RECIPE), ('crops', CROP)):
        plain = detail_text(kind, value)
        assert 'DO_NOT_DISPLAY_SOURCE_PATH' not in plain
        assert '{' not in plain and '\\n' not in plain
    assert detail_modules('crops', {})[0]['metrics'][0][1] == '未确认'


def check_ui():
    root = tk.Tk()
    root.withdraw()
    errors = []
    def callback_error(kind, error, tb):
        errors.append(error)
        traceback.print_exception(kind, error, tb)
    root.report_callback_exception = callback_error
    app = None
    fixture_home = None
    def pump():
        root.update_idletasks()
        root.update()
        assert not errors, f'Tk callback errors: {errors}'
    def wait_for(predicate, message, seconds=8):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            pump()
            if predicate():
                return
            time.sleep(0.01)
        raise AssertionError(message)
    try:
        from app_paths import RuntimePaths, resource_root, write_json
        fixture_home = tempfile.TemporaryDirectory(prefix='desktop-ui-')
        paths = RuntimePaths(Path(fixture_home.name), resource_root()).ensure()
        for kind, fixture in (('recipes', RECIPE), ('crops', CROP)):
            rows = [dict(fixture, id=f'Fixture-{index}', nameZh='演示坩埚' if kind == 'recipes' else '演示作物',
                         nameEn=f'Fixture {index}') for index in range(25)]
            write_json(paths.data / (kind + '.json'), {kind: rows})
        app = Application(root, paths=paths, prompt_for_settings=False)
        wait_for(lambda: app.ready, 'Database initialization timeout', 25)
        assert app.style.theme_use() == 'clam'
        assert app.style.lookup('Accent.TButton', 'background') == '#356B55'
        assert app.update_notice_var.get() == '本次运行暂无更新'
        recipe, crop = app.sections
        assert tuple(recipe.tree['columns']) == ('nameZh', 'nameEn', 'source')
        assert recipe.tree.heading('nameZh', 'text') == '中文名称'
        assert recipe.tree.heading('nameEn', 'text') == '英文名称 / ID'
        assert recipe.tree.heading('source', 'text') == '来源'
        assert recipe.tree.column('nameZh', 'stretch') == 0
        assert recipe.tree.column('nameEn', 'stretch') == 0
        assert recipe.tree.column('source', 'stretch') == 0
        assert len([child for child in recipe.tree.master.winfo_children() if child.winfo_class() == 'TScrollbar']) >= 2
        band_labels = [widget.cget('text') for widget in widgets(recipe.frame)
                       if widget.winfo_class() == 'Label']
        assert all(title in band_labels for title in ('01 · 中文区', '02 · 英文区', '03 · 来源区'))
        assert len(recipe.result_separators) == 2
        for section in app.sections:
            wait_for(lambda: bool(section.tree.get_children()), 'Initial query timeout')
            assert len(section.tree.get_children()) == 20
            values = section.tree.item(section.tree.get_children()[0], 'values')
            assert len(values) == 3 and all(str(value) for value in values)
        recipe.query.set('坩埚')
        wait_for(lambda: recipe.debounce is None and any('坩埚' in str(recipe.tree.item(key, 'values')) for key in recipe.tree.get_children()), 'Search results missing')
        for section in app.sections:
            key = section.tree.get_children()[0]
            section.tree.selection_set(key)
            section.select()
            wait_for(lambda: section.detail.value is not None, 'Detail callback timeout')
            assert len(section.tree.get_children()) <= 20
        assert [module['title'] for module in recipe.detail.modules] == ['配方概况', '材料与工具', '产出', '制作条件']
        assert [module['title'] for module in crop.detail.modules] == ['生长周期', '播种与水分', '药用作用', '病害与治疗', '用途']

        def submit_inline(work, done, fail):
            try:
                done(work())
            except Exception as error:
                fail(error)
        from app_paths import RuntimePaths
        from local_sources import SourceSettings
        with tempfile.TemporaryDirectory() as td:
            game = Path(td)/'game';(game/'media/scripts').mkdir(parents=True)
            app.sources = SourceSettings(str(game))
            app.paths = RuntimePaths(Path(td)/'userdata', app.paths.resources).ensure()
            with patch('recipe_index.scan', return_value={'addedRecipes': 4, 'modifiedRecipes': 2, 'removedRecipes': 1, 'recipeCount': 11}), patch('farming_index.scan', return_value={'stats': {'crops': 78}, 'diff': {'added': 2, 'changed': 1, 'removed': 0}}), patch.object(app.store, 'refresh'), patch.object(app, 'submit', submit_inline):
                recipe.update_button.invoke()
                assert app.update_notice_var.get() == '本次配方更新：新增 4 条，修改 2 条，删除 1 条；当前共 11 条'
                crop.update_button.invoke()
                assert app.update_notice_var.get() == '本次种植更新：当前 78 种；源文件新增 2、修改 1、删除 0 个'
                for section in app.sections:
                    assert not section.update_button.instate(['disabled'])
            with patch('recipe_index.scan', side_effect=RuntimeError('模拟更新失败')), patch.object(app, 'submit', submit_inline):
                recipe.update_button.invoke()
                assert app.update_notice_var.get() == '更新失败：模拟更新失败'
                assert not recipe.update_button.instate(['disabled'])
        pump()
        app.set_update_notice('本次配方更新：新增 4 条，修改 2 条，删除 1 条；当前共 11 条', 'SuccessNotice.TLabel')
        root.deiconify()
        notebook = root.nametowidget(recipe.frame.winfo_parent())
        for geometry in ('1440x820', '1100x620'):
            root.geometry(geometry)
            for section, fixture in ((recipe, RECIPE), (recipe, VEHICLE_RECIPE), (crop, CROP)):
                notebook.select(section.frame)
                section.detail.show(fixture)
                pump()
                panel = section.detail
                assert section.query_entry.winfo_width() > 250
                assert section.tree.winfo_width() > 250 and section.tree.winfo_height() > 100, (geometry, section.kind, section.tree.winfo_width(), section.tree.winfo_height())
                assert section.tree.winfo_width() > section.detail.canvas.winfo_width(), (geometry, section.kind, section.tree.winfo_width(), section.detail.canvas.winfo_width())
                assert section.tree.column('nameZh', 'minwidth') == 150
                assert section.tree.column('nameEn', 'minwidth') == 190
                assert section.tree.column('source', 'minwidth') == 140
                if geometry == '1100x620':
                    assert section.tree.xview()[1] < 1.0, (geometry, section.kind, section.tree.xview())
                    assert section.xscrollbar.winfo_ismapped()
                    section._position_result_separators()
                    assert section.result_separators[0].winfo_ismapped()
                    section._scroll_x('moveto',1.0)
                    pump()
                    assert section.tree.xview()[0] > 0.0
                    assert section.result_separators[1].winfo_ismapped()
                    section._scroll_x('moveto',0.0)
                    pump()
                    assert section.tree.xview()[0] == 0.0
                    assert section.result_separators[0].winfo_ismapped()
                    section.tree.event_generate('<Shift-MouseWheel>', delta=-120)
                    pump()
                    assert section.tree.xview()[0] > 0.0, 'Shift+wheel must move the result table horizontally'
                    section._scroll_x('moveto',0.0)
                    pump()
                assert panel.scrollbar.winfo_ismapped()
                assert len(panel.cards) == len(panel.modules)
                assert len(panel.content.winfo_children()) == len(panel.cards) + 1
                labels = label_texts(panel.content)
                assert all(module['title'] in labels for module in panel.modules)
                assert not any('DO_NOT_DISPLAY_SOURCE_PATH' in text for text in labels)
                if fixture is CROP:
                    sowing = panel.cards[1]
                    sowing_labels = [widget for widget in widgets(sowing) if widget.winfo_class() == 'Label']
                    for label in sowing_labels:
                        assert tkfont.Font(font=label.cget('font')).actual('size') >= 11 or label.cget('text') == '02'
                    for title in ('播种与水分', '播种月份', '水分需求'):
                        label = next(widget for widget in sowing_labels if widget.cget('text') == title)
                        font = tkfont.Font(font=label.cget('font'))
                        assert font.actual('size') == 12 and font.actual('weight') == 'bold'
                    categories = ('适播月份', '最佳月份', '风险月份', '不利月份')
                    colors = {widget.cget('foreground') for widget in sowing_labels if widget.cget('text') in categories}
                    assert len(colors) == 4
                    water_values = [next(widget for widget in sowing_labels if widget.cget('text') == value) for value in ('0', '35', '未声明')]
                    assert all(tkfont.Font(font=widget.cget('font')).actual('size') == 16 for widget in water_values)
                    if geometry == '1100x620':
                        assert water_values[-1].winfo_rooty() > water_values[0].winfo_rooty(), 'Water tiles must wrap in a narrow pane'
                    else:
                        assert len({widget.winfo_rooty() for widget in water_values}) == 1
                if fixture is VEHICLE_RECIPE:
                    assert labels.count('任选其一 · 5 种材料') == 1
                    assert labels.count('×1') == 5
                    assert not any(' 或 ' in text for text in labels)
                    primary_labels = []
                    secondary_labels = []
                    for candidate in fixture['inputs'][0]['alternatives']:
                        primary = [widget for widget in widgets(panel.content) if widget.winfo_class() == 'Label' and widget.cget('text') == candidate['nameZh']]
                        secondary = [widget for widget in widgets(panel.content) if widget.winfo_class() == 'Label' and widget.cget('text') == candidate['nameEn']]
                        assert len(primary) == len(secondary) == 1
                        assert secondary[0].winfo_rooty() >= primary[0].winfo_rooty() + primary[0].winfo_height()
                        assert secondary[0].cget('foreground') == '#64736B'
                        primary_labels.append(primary[0])
                        secondary_labels.append(secondary[0])
                    for previous, following in zip(secondary_labels, primary_labels[1:]):
                        assert following.winfo_rooty() >= previous.winfo_rooty() + previous.winfo_height()
                    assert len({label.winfo_rootx() for label in primary_labels + secondary_labels}) == 1
                bounds = panel.canvas.bbox('all')
                assert bounds[2] <= panel.canvas.winfo_width() + 1
                assert bounds[3] > panel.canvas.winfo_height()
                left = panel.canvas.winfo_rootx()
                right = left + panel.canvas.winfo_width()
                for child in widgets(panel.content):
                    if child.winfo_class() == 'Label':
                        assert child.winfo_rootx() >= left
                        assert child.winfo_rootx() + child.winfo_width() <= right + 1
                        assert int(child.cget('wraplength')) <= child.winfo_width(), (geometry, section.kind, child.cget('text'), child.winfo_width(), child.cget('wraplength'))
                assert panel.canvas.yview()[0] == 0
                old_tree_view = section.tree.yview()
                panel.cards[0].event_generate('<MouseWheel>', delta=-120)
                pump()
                assert panel.canvas.yview()[0] > 0, 'Wheel must work over card children'
                assert section.tree.yview() == old_tree_view, 'Detail wheel changed the result list'
                panel.canvas.yview_moveto(1)
                pump()
                assert panel.canvas.yview()[1] > 0.98
                assert app.update_notice_label.winfo_ismapped()
                assert app.update_footer.winfo_y() + app.update_footer.winfo_height() <= app.shell.winfo_height()
                pager_buttons = [child for child in widgets(section.frame) if child.winfo_class() == 'TButton' and child.cget('text') in ('上一页', '下一页')]
                assert len(pager_buttons) == 2
                for button in pager_buttons:
                    assert button.winfo_ismapped() and button.winfo_height() >= button.winfo_reqheight()
                    assert button.winfo_rooty() + button.winfo_height() <= app.update_footer.winfo_rooty()
                panel.show(fixture)
                pump()
                assert panel.canvas.yview()[0] == 0, 'New entry must start at the top'
        notebook.select(crop.frame)
        crop.detail.show(dict(CROP, sowMonth=list(range(1, 13)), bestMonth=[], riskMonths=None))
        pump()
        sowing = crop.detail.cards[1]
        first_row = next(widget for widget in widgets(sowing) if widget.winfo_class() == 'Label' and widget.cget('text') == '适播月份').master
        month_chips = [widget for widget in widgets(first_row) if widget.winfo_class() == 'Label' and widget.cget('text').endswith('月')]
        assert [widget.cget('text') for widget in month_chips] == [f'{month}月' for month in range(1, 13)]
        assert len({widget.winfo_rooty() for widget in month_chips}) > 1
        for widget in month_chips:
            assert widget.winfo_rootx() + widget.winfo_width() <= crop.detail.canvas.winfo_rootx() + crop.detail.canvas.winfo_width()
        assert label_texts(sowing).count('未声明') == 3
        assert '适播月份：1、2、3、4、5、6、7、8、9、10、11、12 月' in detail_text('crops', crop.detail.value)
        long_recipe = dict(RECIPE, nameZh='长标题布局验证' * 8, nameEn='LONG_ENGLISH_NAME_' * 12, source='较长来源名称测试' * 12)
        long_recipe['inputs'] = [{'count': 1, 'nameZh': '长材料名称' * 30, 'flags': ['长条件说明' * 25]}]
        notebook.select(recipe.frame)
        recipe.detail.show(long_recipe)
        pump()
        assert recipe.detail.canvas.bbox('all')[2] <= recipe.detail.canvas.winfo_width() + 1
        original_count = len(list(widgets(recipe.detail.content)))
        click_binding = recipe.detail.canvas.bind('<Button-1>')
        for _ in range(3):
            recipe.detail.show(long_recipe)
            pump()
            assert len(list(widgets(recipe.detail.content))) == original_count
            assert recipe.detail.canvas.bind('<Button-1>') == click_binding
        recipe.detail.show(None)
        pump()
        recipe.detail.canvas.event_generate('<MouseWheel>', delta=-120)
        pump()
        assert recipe.detail.canvas.yview()[0] == 0, 'Short/empty details must not scroll into blank space'
        assert not recipe.detail.modules and not recipe.detail.cards
    finally:
        if app is not None:
            app.close()
            app.pool.shutdown(wait=True, cancel_futures=True)
        else:
            root.destroy()
        if fixture_home is not None:
            fixture_home.cleanup()


if __name__ == '__main__':
    start = time.monotonic()
    check_models()
    check_ui()
    print('PASS detail modules, quantities, herbs, responsive cards, local scrolling, queries, and update footer')
    print('elapsed_seconds', round(time.monotonic() - start, 3))
