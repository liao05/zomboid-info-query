"""Lightweight native UI. Only current-page summaries and selected detail enter Tk."""
from pathlib import Path
import concurrent.futures
import queue
import logging
import os
import tkinter as tk
from tkinter import ttk, messagebox
from desktop_store import Store
from app_paths import RuntimePaths
from local_sources import SourceSettings, load_settings, pending_kinds, resolved_mod_paths, scan_dataset, validate_settings

ROOT=Path(__file__).resolve().parent
TITLE='僵毁信息查询'
PALETTE={
    'background':'#F1F4F2','surface':'#FFFFFF','toolbar':'#E7EDE9','row_alt':'#F4F7F5',
    'text':'#26332D','muted':'#64736B','border':'#D3DDD6','accent':'#356B55',
    'accent_hover':'#2B5A46','accent_dark':'#234A39','accent_soft':'#DCEBE2',
    'notice':'#FBF0DE','notice_text':'#805A24','success':'#E4F1E9','success_text':'#2C6347',
    'error':'#F8E8E5','error_text':'#963D34','detail_bg':'#EFF3F0'
}
FONT=('Microsoft YaHei UI',10)


def configure_style(root):
    style=ttk.Style(root)
    if 'clam' in style.theme_names():style.theme_use('clam')
    style.configure('.',font=FONT,background=PALETTE['background'],foreground=PALETTE['text'])
    style.configure('App.TFrame',background=PALETTE['background'])
    style.configure('Header.TFrame',background=PALETTE['accent'])
    style.configure('Toolbar.TFrame',background=PALETTE['toolbar'])
    style.configure('Pane.TFrame',background=PALETTE['surface'])
    style.configure('Footer.TFrame',background=PALETTE['background'])
    style.configure('UpdateFooter.TFrame',background=PALETTE['toolbar'])
    style.configure('NeutralNotice.TLabel',background=PALETTE['toolbar'],foreground=PALETTE['muted'],font=('Microsoft YaHei UI',9,'bold'),padding=(10,7))
    style.configure('AppTitle.TLabel',background=PALETTE['accent'],foreground='#FFFFFF',font=('Microsoft YaHei UI',16,'bold'))
    style.configure('Field.TLabel',background=PALETTE['toolbar'],foreground=PALETTE['muted'],font=('Microsoft YaHei UI',9,'bold'))
    style.configure('PaneTitle.TLabel',background=PALETTE['surface'],foreground=PALETTE['text'],font=('Microsoft YaHei UI',11,'bold'))
    style.configure('Count.TLabel',background=PALETTE['surface'],foreground=PALETTE['muted'],font=('Microsoft YaHei UI',9))
    style.configure('Status.TLabel',background=PALETTE['background'],foreground=PALETTE['muted'],font=('Microsoft YaHei UI',9))
    style.configure('TEntry',fieldbackground=PALETTE['surface'],foreground=PALETTE['text'],padding=(9,7),borderwidth=1)
    style.configure('TCombobox',fieldbackground=PALETTE['surface'],background=PALETTE['surface'],foreground=PALETTE['text'],padding=(8,6),arrowcolor=PALETTE['muted'])
    style.map('TCombobox',fieldbackground=[('readonly',PALETTE['surface'])],selectbackground=[('readonly',PALETTE['surface'])],selectforeground=[('readonly',PALETTE['text'])])
    style.configure('TButton',background=PALETTE['surface'],foreground=PALETTE['text'],padding=(11,7),borderwidth=0)
    style.map('TButton',background=[('disabled',PALETTE['toolbar']),('pressed',PALETTE['accent_soft']),('active',PALETTE['accent_soft'])],foreground=[('disabled',PALETTE['muted'])])
    style.configure('Accent.TButton',background=PALETTE['accent'],foreground='#FFFFFF',padding=(15,9),font=('Microsoft YaHei UI',10,'bold'))
    style.map('Accent.TButton',background=[('disabled','#9AAFA3'),('pressed',PALETTE['accent_dark']),('active',PALETTE['accent_hover'])],foreground=[('disabled','#F4F7F5')])
    style.configure('Secondary.TButton',background=PALETTE['surface'],foreground=PALETTE['accent_dark'],padding=(10,6),borderwidth=1,relief='solid')
    style.map('Secondary.TButton',background=[('pressed',PALETTE['accent_soft']),('active',PALETTE['accent_soft'])])
    style.configure('TNotebook',background=PALETTE['background'],borderwidth=0,tabmargins=(8,0,8,0))
    style.configure('TNotebook.Tab',background=PALETTE['toolbar'],foreground=PALETTE['muted'],padding=(18,10),font=('Microsoft YaHei UI',10,'bold'),borderwidth=0)
    style.map('TNotebook.Tab',background=[('selected',PALETTE['surface']),('active','#EFF3F0')],foreground=[('selected',PALETTE['accent_dark'])])
    style.configure('Treeview',background=PALETTE['surface'],fieldbackground=PALETTE['surface'],foreground=PALETTE['text'],rowheight=29,borderwidth=0,font=FONT)
    style.configure('Treeview.Heading',background=PALETTE['toolbar'],foreground=PALETTE['muted'],font=('Microsoft YaHei UI',9,'bold'),padding=(9,8),relief='flat')
    style.map('Treeview',background=[('selected',PALETTE['accent_soft'])],foreground=[('selected',PALETTE['accent_dark'])])
    style.configure('TSeparator',background=PALETTE['border'])
    for name,bg,fg in (('InfoNotice',PALETTE['notice'],PALETTE['notice_text']),('SuccessNotice',PALETTE['success'],PALETTE['success_text']),('ErrorNotice',PALETTE['error'],PALETTE['error_text'])):
        style.configure(name+'.TLabel',background=bg,foreground=fg,font=('Microsoft YaHei UI',9,'bold'),padding=(10,7))
    return style

def names(obj):
    return ' / '.join(dict.fromkeys(str(obj.get(k,'')) for k in ('nameZh','nameEn') if obj.get(k))) or str(obj.get('id','未确认'))

def display_value(value, missing='未声明'):
    if value is None or value == '':
        return missing
    if isinstance(value, (list, tuple)):
        return '、'.join(display_value(item, '') for item in value) or missing
    if isinstance(value, dict):
        return '；'.join(f'{key}：{display_value(item)}' for key, item in value.items()) or missing
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return str(value)


def named_list(items, separator='；'):
    return separator.join(names(item) for item in (items or [])) or '未声明'


def recipe_item(item):
    count = item.get('count', 1)
    alternatives = item.get('alternatives') or []
    candidates = alternatives or item.get('tagDetails') or [item]
    choices = []
    for candidate in candidates:
        amount = count * candidate.get('quantityMultiplier', 1) if alternatives else count
        zh, en = candidate.get('nameZh'), candidate.get('nameEn')
        choices.append({'quantity': display_value(amount),
                        'name': zh or en or str(candidate.get('id', '未确认')),
                        'secondary': en if zh and en and zh != en else ''})
    if len(choices) > 1:
        unit = '种工具' if item.get('isTool') else '种材料'
        title = f'任选其一 · {len(choices)} {unit}'
    else:
        title = f"{choices[0]['quantity']} × {names(candidates[0])}"
    notes = ['制作后保留'] if item.get('isTool') else []
    if item.get('flags'):
        notes.append('条件：' + '；'.join(map(str, item['flags'])))
    for tag in item.get('tagDetails') or []:
        if tag.get('members'):
            notes.append('可用示例：' + named_list(tag['members']))
    return {'title': title, 'choices': choices, 'notes': notes}


def detail_modules(kind, value):
    if kind == 'recipes':
        inputs = value.get('inputs') or []
        return [
            {'title': '配方概况', 'tone': 'green', 'groups': [], 'rows': [
                ('配方分类', display_value(value.get('category'))),
                ('游戏分支', display_value((value.get('sourceContext') or {}).get('branch')))]},
            {'title': '材料与工具', 'tone': 'green', 'groups': [
                ('消耗材料', [recipe_item(item) for item in inputs if not item.get('isTool')]),
                ('保留工具', [recipe_item(item) for item in inputs if item.get('isTool')])]},
            {'title': '产出', 'tone': 'blue', 'items': [recipe_item(item) for item in value.get('outputs') or []]},
            {'title': '制作条件', 'tone': 'sand', 'rows': [
                ('制作站', named_list(value.get('workstations'), ' 或 ')),
                ('制作位置', named_list(value.get('craftLocations')))]}
        ]
    growth, water = value.get('growth') or {}, value.get('water') or {}
    metrics = []
    for label, key in (('预计成熟', 'matureDays'), ('预计收获', 'harvestDays'), ('预计留种', 'fullGrownDays')):
        days = growth.get(key)
        metrics.append((label, display_value(round(days, 2) if isinstance(days, (int, float)) else days, '未确认')))
    month_rows, month_tags = [], []
    for label, key in (('适播月份', 'sowMonth'), ('最佳月份', 'bestMonth'), ('风险月份', 'riskMonths'), ('不利月份', 'badMonths')):
        months = value.get(key)
        text = display_value(months)
        calendar_months = isinstance(months, list) and months and all(type(month) is int and 1 <= month <= 12 for month in months)
        if calendar_months:
            text += ' 月'
        month_rows.append((label, text))
        month_tags.append([f'{month}月' for month in months] if calendar_months else [text])
    herbs = []
    for effect in value.get('medicinalEffects') or []:
        usage = ' / '.join(part for part in (effect.get('usageZh'), effect.get('usageEn')) if part)
        attributes = []
        for attr in effect.get('attributes') or []:
            label = names(attr) if attr.get('nameZh') or attr.get('nameEn') else str(attr.get('property', '作用数值'))
            attributes.append(f"{label}：{display_value(attr.get('value'))}")
        herbs.append({'title': names(effect), 'notes': [usage] if usage else [],
                      'warning': effect.get('limitsZh') or '', 'attributes': attributes})
    diseases = []
    for disease in value.get('diseases') or []:
        treatment = ' / '.join(part for part in (disease.get('treatmentZh'), disease.get('treatmentEn')) if part)
        diseases.append({'title': names(disease), 'notes': [treatment] if treatment else []})
    return [
        {'title': '生长周期', 'tone': 'green', 'metrics': metrics,
         'note': '单位：游戏天。默认速度、正常护理下的估计；天气、病害和沙盒设置会影响实际时间。'},
        {'title': '播种与水分', 'tone': 'blue', 'layout': 'planting', 'month_tags': month_tags, 'row_groups': [
            ('播种月份', month_rows), ('水分需求', [(label, display_value(water.get(key))) for label, key in (
                ('初始水分', 'initial'), ('生长下限', 'growthMinimum'), ('最高水分', 'maximum'))])]},
        {'title': '药用作用', 'tone': 'plum', 'items': herbs, 'empty': '暂无已确认的药用作用'},
        {'title': '病害与治疗', 'tone': 'sand', 'items': diseases,
         'note': '以下按原版规则整理；MOD 动态覆盖需另行核对。'},
        {'title': '用途', 'tone': 'green', 'items': [{'title': names(item), 'notes': []} for item in value.get('uses') or []]}
    ]


def detail_text(kind, value):
    """Plain-text representation shares the card model, including copyable detail."""
    lines = [names(value), '来源：' + display_value(value.get('source'))]
    for module in detail_modules(kind, value):
        lines.extend(['', module['title']])
        if module.get('note'):
            lines.append(module['note'])
        for label, content in module.get('metrics', []):
            lines.append(f'{label}：{content}')
        for label, content in module.get('rows', []):
            lines.append(f'{label}：{content}')
        for group, rows in module.get('row_groups', []):
            lines.append(group)
            lines.extend(f'{label}：{content}' for label, content in rows)
        groups = module.get('groups', [])
        if 'items' in module:
            groups = [('', module['items'])]
        for group, items in groups:
            if group:
                lines.append(group)
            if not items:
                lines.append(module.get('empty', '暂无记录'))
            for item in items:
                if item.get('choices'):
                    if len(item['choices']) > 1:
                        lines.append(item['title'])
                    for choice in item['choices']:
                        lines.append(f"  ×{choice['quantity']}  {choice['name']}")
                        if choice['secondary']:
                            lines.append('      ' + choice['secondary'])
                else:
                    lines.append(item['title'])
                lines.extend(item.get('notes', []))
                lines.extend(item.get('attributes', []))
                if item.get('warning'):
                    lines.append(item['warning'])
    return chr(10).join(lines)


class DetailPanel(ttk.Frame):
    """Only the selected record owns widgets; scrolling stays local to this pane."""
    TONES = {'green': ('#E6F0E8', '#356B55'), 'blue': ('#E8EFF7', '#3F6489'),
             'sand': ('#F6EEDC', '#80632C'), 'plum': ('#EEE9F4', '#6B537E')}

    def __init__(self, parent, kind):
        super().__init__(parent, style='Pane.TFrame')
        self.kind, self.value, self.modules = kind, None, []
        self.cards, self.reset_job = [], None
        self.canvas = tk.Canvas(self, width=420, height=220, background=PALETTE['detail_bg'],
                                highlightthickness=0, bd=0, yscrollincrement=24, takefocus=True)
        self.scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.content = tk.Frame(self.canvas, background=PALETTE['detail_bg'], padx=6, pady=6)
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.canvas.bind('<Configure>', self._resize)
        self.content.bind('<Configure>', self._layout)
        self.bind('<Destroy>', self._destroy)
        for sequence, direction in (('<Up>', -1), ('<Down>', 1), ('<Prior>', -1), ('<Next>', 1)):
            unit = 'pages' if sequence in ('<Prior>', '<Next>') else 'units'
            self.canvas.bind(sequence, lambda event, step=direction, mode=unit: self._scroll(step, mode))
        self.canvas.bind('<Home>', lambda event: self._move(0))
        self.canvas.bind('<End>', lambda event: self._move(1))
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label='复制条目详情', command=self.copy_detail)
        self._bind_controls(self.canvas)
        self.show(None)

    def _destroy(self, event):
        if event.widget is self and self.reset_job:
            self.after_cancel(self.reset_job)
            self.reset_job = None

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)

    def _layout(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def _scroll(self, step, mode='units'):
        self.canvas.yview_scroll(step, mode)
        return 'break'

    def _move(self, fraction):
        self.canvas.yview_moveto(fraction)
        return 'break'

    def _wheel(self, event):
        number, delta = getattr(event, 'num', None), getattr(event, 'delta', 0)
        if number in (4, 5):
            step = -3 if number == 4 else 3
        elif delta:
            step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        else:
            return 'break'
        return self._scroll(step)

    def _popup(self, event):
        if self.value is not None:
            try:
                self.menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.menu.grab_release()
        return 'break'

    def _bind_controls(self, widget):
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            widget.bind(sequence, self._wheel)
        widget.bind('<Button-1>', lambda event: self.canvas.focus_set(), add='+')
        widget.bind('<Button-3>', self._popup)
        for child in widget.winfo_children():
            self._bind_controls(child)

    def copy_detail(self):
        if self.value is not None:
            self.clipboard_clear()
            self.clipboard_append(detail_text(self.kind, self.value))

    def _label(self, parent, text, *, color=None, bg=None, size=10, bold=False):
        label = tk.Label(parent, text=text, background=bg or PALETTE['surface'],
                         foreground=color or PALETTE['text'], font=(FONT[0], size, 'bold' if bold else 'normal'),
                         anchor='w', justify='left', bd=0, padx=0, pady=0, wraplength=260)
        def wrap(event):
            width = max(16, event.width - 2)
            if int(label.cget('wraplength')) != width:
                label.configure(wraplength=width)
        label.bind('<Configure>', wrap)
        return label

    def _rows(self, parent, rows):
        for label, value in rows:
            row = tk.Frame(parent, background=PALETTE['surface'])
            row.pack(fill='x', pady=4)
            row.grid_columnconfigure(1, weight=1)
            field = self._label(row, label, size=9, color=PALETTE['muted'])
            field.configure(width=11)
            field.grid(row=0, column=0, sticky='nw', padx=(0, 8))
            self._label(row, value).grid(row=0, column=1, sticky='ew')

    def _notice(self, parent, text):
        frame = tk.Frame(parent, background=PALETTE['notice'], padx=8, pady=7)
        frame.pack(fill='x', pady=(4, 6))
        self._label(frame, text, size=9, color=PALETTE['notice_text'], bg=PALETTE['notice']).pack(fill='x')

    def _choices(self, parent, item):
        multiple = len(item['choices']) > 1
        group = tk.Frame(parent, background=PALETTE['surface'], bd=0,
                         highlightbackground=PALETTE['border'], highlightthickness=1 if multiple else 0)
        group.pack(fill='x', pady=3)
        if multiple:
            heading = tk.Frame(group, background=PALETTE['accent_soft'], padx=9, pady=6)
            heading.pack(fill='x')
            self._label(heading, item['title'], size=9, bold=True,
                        bg=PALETTE['accent_soft'], color=PALETTE['accent_dark']).pack(fill='x')
        for index, choice in enumerate(item['choices']):
            if index:
                ttk.Separator(group).pack(fill='x', padx=9)
            row = tk.Frame(group, background=PALETTE['surface'], padx=9 if multiple else 0, pady=7)
            row.pack(fill='x')
            tk.Label(row, text='×' + choice['quantity'], background=PALETTE['accent_soft'],
                     foreground=PALETTE['accent_dark'], font=(FONT[0], 9, 'bold'),
                     bd=0, padx=7, pady=3).pack(side='left', anchor='n', padx=(0, 9))
            name = tk.Frame(row, background=PALETTE['surface'])
            name.pack(side='left', fill='x', expand=True)
            self._label(name, choice['name']).pack(fill='x')
            if choice['secondary']:
                self._label(name, choice['secondary'], size=9, color=PALETTE['muted']).pack(fill='x', pady=(3, 0))
        return group

    def _items(self, parent, items, empty='暂无记录'):
        if not items:
            self._label(parent, empty, size=9, color=PALETTE['muted']).pack(fill='x', pady=4)
        for index, item in enumerate(items):
            if index:
                ttk.Separator(parent).pack(fill='x', pady=7)
            row = tk.Frame(parent, background=PALETTE['surface'])
            row.pack(fill='x', pady=3)
            body = tk.Frame(row, background=PALETTE['surface'])
            if item.get('choices'):
                body.pack(fill='x', expand=True)
                self._choices(body, item)
            else:
                marker = tk.Label(row, text='•', background=PALETTE['surface'], foreground=PALETTE['accent'], font=(FONT[0], 11, 'bold'))
                marker.pack(side='left', anchor='n', padx=(0, 6))
                body.pack(side='left', fill='x', expand=True)
                self._label(body, item['title'], bold=True).pack(fill='x')
            for note in item.get('notes', []):
                self._label(body, note, size=9, color=PALETTE['muted']).pack(fill='x', pady=(4, 0))
            for attribute in item.get('attributes', []):
                self._label(body, attribute, size=9, color=PALETTE['accent']).pack(fill='x', pady=(4, 0))
            if item.get('warning'):
                self._notice(body, item['warning'])

    def _subheading(self, parent, text):
        self._label(parent, text, size=9, bold=True, color=PALETTE['accent']).pack(fill='x', pady=(5, 5))

    def _flow_tiles(self, area, tiles, minimum=0, stretch=False):
        """Reflow existing tiles when the pane width changes, without rebuilding widgets."""
        for index, tile in enumerate(tiles):
            tile.grid(row=index, column=0, sticky='ew' if stretch else 'w', padx=(0, 6), pady=(0, 6))
        layout = None
        def reflow(event):
            nonlocal layout
            tile_width = minimum or max((tile.winfo_reqwidth() for tile in tiles), default=1)
            count = max(1, min(len(tiles), event.width // (tile_width + 6)))
            shrink = count == 1 and tile_width + 6 > event.width
            if (count, shrink) == layout:
                return
            for column in range(len(tiles)):
                area.grid_columnconfigure(column, weight=1 if (stretch or shrink) and column < count else 0,
                                          uniform='tiles' if stretch and column < count else '')
            for index, tile in enumerate(tiles):
                tile.grid_configure(row=index // count, column=index % count, sticky='ew' if stretch or shrink else 'w')
            layout = count, shrink
        area.bind('<Configure>', reflow)

    def _planting(self, parent, module):
        month_group, water_group = module['row_groups']
        self._label(parent, month_group[0], size=12, bold=True, color='#3F6489').pack(fill='x', pady=(2, 9))
        colors = (('#EDF5EF', '#DCECDF', '#356B55'), ('#EAF3F7', '#D9EAF2', '#365F7A'),
                  ('#FBF3E5', '#F7E6C1', '#805A24'), ('#FAEDEA', '#F2DAD4', '#963D34'))
        for (label, _), tags, (background, chip_background, foreground) in zip(month_group[1], module['month_tags'], colors):
            row = tk.Frame(parent, background=background, padx=10, pady=9)
            row.pack(fill='x', pady=(0, 7))
            row.grid_columnconfigure(1, weight=1)
            field = self._label(row, label, size=11, bold=True, color=foreground, bg=background)
            field.configure(width=8)
            field.grid(row=0, column=0, sticky='nw', padx=(0, 9), pady=(4, 0))
            holder = tk.Frame(row, background=background)
            holder.grid(row=0, column=1, sticky='ew')
            chips = []
            for text in tags:
                chip = tk.Frame(holder, background=chip_background, padx=8, pady=5)
                if text.endswith('月') and text[:-1].isdigit():
                    tk.Label(chip, text=text, font=(FONT[0], 11, 'bold'), bg=chip_background,
                             fg=foreground, bd=0, padx=0, pady=0).pack()
                else:
                    self._label(chip, text, size=11, bold=True, bg=chip_background, color=foreground).pack(fill='x')
                chips.append(chip)
            self._flow_tiles(holder, chips)
        ttk.Separator(parent).pack(fill='x', pady=(5, 12))
        self._label(parent, water_group[0], size=12, bold=True, color='#3F6489').pack(fill='x', pady=(0, 9))
        water = tk.Frame(parent, background=PALETTE['surface'])
        water.pack(fill='x')
        tiles = []
        for label, value in water_group[1]:
            tile = tk.Frame(water, background='#EAF2F8', padx=12, pady=12,
                            highlightbackground='#D4E2ED', highlightthickness=1, bd=0)
            self._label(tile, label, size=11, bg='#EAF2F8', color='#47657C').pack(fill='x')
            self._label(tile, value, size=16, bold=True, bg='#EAF2F8', color='#2D5877').pack(fill='x', pady=(6, 0))
            tiles.append(tile)
        self._flow_tiles(water, tiles, minimum=125, stretch=True)

    def _module(self, module, number):
        card = tk.Frame(self.content, background=PALETTE['surface'], highlightbackground=PALETTE['border'], highlightthickness=1, bd=0)
        card.pack(fill='x', pady=(0, 7))
        self.cards.append(card)
        bg, accent = self.TONES[module['tone']]
        heading = tk.Frame(card, background=bg, padx=8, pady=6)
        heading.pack(fill='x')
        tk.Label(heading, text=f'{number:02}', background=accent, foreground='#FFFFFF', font=(FONT[0], 9, 'bold'), padx=5, pady=1).pack(side='left', padx=(0, 8))
        self._label(heading, module['title'], bg=bg, color=accent, size=12 if module.get('layout') == 'planting' else 10, bold=True).pack(side='left', fill='x', expand=True)
        body = tk.Frame(card, background=PALETTE['surface'], padx=9, pady=7)
        body.pack(fill='x')
        if module.get('layout') == 'planting':
            self._planting(body, module)
            return
        if 'metrics' in module:
            metrics = tk.Frame(body, background=PALETTE['surface'])
            metrics.pack(fill='x', pady=(0, 4))
            for column, (label, value) in enumerate(module['metrics']):
                metrics.grid_columnconfigure(column, weight=1, uniform='metrics')
                tile = tk.Frame(metrics, background=bg, padx=7, pady=8)
                tile.grid(row=0, column=column, sticky='nsew', padx=(0, 4))
                self._label(tile, label, size=9, color=PALETTE['muted'], bg=bg).pack(fill='x')
                self._label(tile, value, size=14, bold=True, color=accent, bg=bg).pack(fill='x', pady=(4, 0))
        if module.get('note'):
            self._notice(body, module['note'])
        self._rows(body, module.get('rows', []))
        for index, (title, rows) in enumerate(module.get('row_groups', [])):
            if index:
                ttk.Separator(body).pack(fill='x', pady=7)
            self._subheading(body, title)
            self._rows(body, rows)
        for index, (title, items) in enumerate(module.get('groups', [])):
            if index:
                ttk.Separator(body).pack(fill='x', pady=7)
            self._subheading(body, title)
            self._items(body, items)
        if 'items' in module:
            self._items(body, module['items'], module.get('empty', '暂无记录'))

    def _reset_scroll(self):
        self.reset_job = None
        self._layout()
        self.canvas.yview_moveto(0)

    def show(self, value):
        if self.reset_job:
            self.after_cancel(self.reset_job)
        self.value, self.modules, self.cards = value, [], []
        for child in self.content.winfo_children():
            child.destroy()
        if value is None:
            self._label(self.content, '从左侧选择条目，查看分模块详情', bg=PALETTE['detail_bg'], color=PALETTE['muted']).pack(fill='x', padx=12, pady=20)
        else:
            header = tk.Frame(self.content, background=PALETTE['accent_dark'], padx=11, pady=9)
            header.pack(fill='x', pady=(0, 8))
            self._label(header, value.get('nameZh') or value.get('nameEn') or value.get('id', '未确认'), bg=PALETTE['accent_dark'], color='#FFFFFF', size=16, bold=True).pack(fill='x')
            if value.get('nameZh') and value.get('nameEn') and value['nameZh'] != value['nameEn']:
                self._label(header, value['nameEn'], bg=PALETTE['accent_dark'], color='#D1E1D7', size=9).pack(fill='x', pady=(3, 0))
            self._label(header, '来源 · ' + display_value(value.get('source')), bg=PALETTE['accent_dark'], color='#D1E1D7', size=9).pack(fill='x', pady=(5, 0))
            self.modules = detail_modules(self.kind, value)
            for number, module in enumerate(self.modules, 1):
                self._module(module, number)
        for child in self.content.winfo_children():
            self._bind_controls(child)
        self.reset_job = self.after_idle(self._reset_scroll)


def format_update_notice(kind, result):
    if kind == 'recipes':
        return (f"本次配方更新：新增 {result.get('addedRecipes', 0)} 条，"
                f"修改 {result.get('modifiedRecipes', 0)} 条，删除 {result.get('removedRecipes', 0)} 条；"
                f"当前共 {result.get('recipeCount', 0)} 条")
    stats = result.get('stats', {})
    diff = result.get('diff', {})
    return (f"本次种植更新：当前 {stats.get('crops', 0)} 种；源文件新增 {diff.get('added', 0)}、"
            f"修改 {diff.get('changed', 0)}、删除 {diff.get('removed', 0)} 个")


class Section:
    def __init__(self,app,notebook,kind,label):
        self.app,self.kind=app,kind;self.page=1;self.pages=1;self.generation=0;self.detail_generation=0;self.debounce=None
        self.frame=ttk.Frame(notebook,style='App.TFrame');notebook.add(self.frame,text=label)
        self.frame.grid_columnconfigure(0,weight=1);self.frame.grid_rowconfigure(1,weight=1)
        toolbar=ttk.Frame(self.frame,style='Toolbar.TFrame',padding=(14,9));toolbar.grid(row=0,column=0,sticky='ew',padx=14,pady=(12,10))
        search_row=ttk.Frame(toolbar,style='Toolbar.TFrame');search_row.pack(fill='x')
        search_group=ttk.Frame(search_row,style='Toolbar.TFrame');search_group.pack(side='left',fill='x',expand=True)
        ttk.Label(search_group,text='搜索内容',style='Field.TLabel').pack(side='left',padx=(0,8))
        self.query=tk.StringVar();self.query_entry=ttk.Entry(search_group,textvariable=self.query,width=40);self.query_entry.pack(side='left',fill='x',expand=True)
        self.update_button=ttk.Button(search_row,text='更新'+label,style='Accent.TButton',command=self.update);self.update_button.pack(side='right',padx=(14,0))
        self.modes={'怎么制作':'make','材料用途':'materials','工具用途':'tools','制作站':'stations','全部内容':'all'}
        self.query_mode=tk.StringVar(value='怎么制作');self.source=tk.StringVar(value='全部来源');self.branch=tk.StringVar(value='全部分支')
        filter_row=ttk.Frame(toolbar,style='Toolbar.TFrame');filter_row.pack(fill='x',pady=(10,0))
        def add_filter(parent,title,variable,values,width):
            group=ttk.Frame(parent,style='Toolbar.TFrame');group.pack(side='left',padx=(0,12))
            ttk.Label(group,text=title,style='Field.TLabel').pack(side='left',padx=(0,6))
            combo=ttk.Combobox(group,textvariable=variable,values=values,state='readonly',width=width)
            combo.pack(side='left');combo.bind('<<ComboboxSelected>>',self.changed)
            return combo
        if kind=='recipes':self.mode_combo=add_filter(filter_row,'查询方式',self.query_mode,list(self.modes),14)
        self.sources=add_filter(filter_row,'来源',self.source,['全部来源'],30)
        self.branches=add_filter(filter_row,'游戏分支',self.branch,['全部分支'],14)
        pane=ttk.Panedwindow(self.frame,orient='horizontal');pane.grid(row=1,column=0,sticky='nsew',padx=14,pady=(0,8))
        left=ttk.Frame(pane,style='Pane.TFrame',padding=(12,10));right=ttk.Frame(pane,style='Pane.TFrame',padding=(8,8));pane.add(left,weight=8);pane.add(right,weight=5)
        left_header=ttk.Frame(left,style='Pane.TFrame');left_header.pack(fill='x')
        ttk.Label(left_header,text='查询结果',style='PaneTitle.TLabel').pack(side='left')
        self.result_count=tk.StringVar(value='');ttk.Label(left_header,textvariable=self.result_count,style='Count.TLabel').pack(side='right')
        ttk.Separator(left,orient='horizontal').pack(fill='x',pady=(9,8))
        result_band=tk.Frame(left,background=PALETTE['surface'])
        result_band.pack(fill='x',pady=(0,6))
        for column, (title, note, background, foreground, weight) in enumerate((
                ('01 · 中文区', '优先显示中文译名', '#E6F0E8', '#356B55', 3),
                ('02 · 英文区', '缺少译名时保留 ID', '#E8EFF7', '#3F6489', 4),
                ('03 · 来源区', '原版或 MOD', '#F6EEDC', '#80632C', 3))):
            result_band.grid_columnconfigure(column, weight=weight, uniform='result-band')
            block=tk.Frame(result_band,background=background,padx=9,pady=5)
            block.grid(row=0,column=column,sticky='ew',padx=(0 if column == 0 else 4,0))
            tk.Label(block,text=title,background=background,foreground=foreground,
                     font=(FONT[0],9,'bold'),anchor='w').pack(fill='x')
            tk.Label(block,text=note,background=background,foreground=PALETTE['muted'],
                     font=(FONT[0],8),anchor='w').pack(fill='x',pady=(2,0))
        self.result_table=tk.Frame(left,background=PALETTE['border'])
        self.result_table.pack(fill='both',expand=True)
        self.result_table.grid_rowconfigure(0,weight=1);self.result_table.grid_columnconfigure(0,weight=1)
        self.tree=ttk.Treeview(self.result_table,columns=('nameZh','nameEn','source'),show='headings',selectmode='browse')
        self.tree.heading('nameZh',text='中文名称',anchor='w')
        self.tree.heading('nameEn',text='英文名称 / ID',anchor='w')
        self.tree.heading('source',text='来源',anchor='w')
        self.tree.column('nameZh',width=250,minwidth=150,stretch=False,anchor='w')
        self.tree.column('nameEn',width=350,minwidth=190,stretch=False,anchor='w')
        self.tree.column('source',width=240,minwidth=140,stretch=False,anchor='w')
        self.tree.tag_configure('row_base',background=PALETTE['surface']);self.tree.tag_configure('row_alt',background=PALETTE['row_alt'])
        self.tree.grid(row=0,column=0,sticky='nsew')
        yscroll=ttk.Scrollbar(self.result_table,orient='vertical',command=self.tree.yview)
        self.xscrollbar=ttk.Scrollbar(self.result_table,orient='horizontal',command=self._scroll_x)
        self.tree.configure(yscrollcommand=yscroll.set,xscrollcommand=self._set_xview)
        yscroll.grid(row=0,column=1,sticky='ns');self.xscrollbar.grid(row=1,column=0,sticky='ew')
        self.result_separators=[]
        for _ in range(2):
            separator=tk.Frame(self.result_table,width=1,background=PALETTE['border'],bd=0,highlightthickness=0)
            self.result_separators.append(separator)
        self.result_table.bind('<Configure>',lambda event:self._position_result_separators(),add='+')
        self.tree.bind('<Configure>',lambda event:self._position_result_separators(),add='+')
        self.tree.bind('<Shift-MouseWheel>',self._horizontal_wheel,add='+')
        self.tree.bind('<Shift-Button-4>',self._horizontal_wheel,add='+')
        self.tree.bind('<Shift-Button-5>',self._horizontal_wheel,add='+')
        self.tree.bind('<<TreeviewSelect>>',self.select)
        right_header=ttk.Frame(right,style='Pane.TFrame');right_header.pack(fill='x')
        ttk.Label(right_header,text='条目详情',style='PaneTitle.TLabel').pack(side='left')
        ttk.Separator(right,orient='horizontal').pack(fill='x',pady=(9,8))
        self.detail=DetailPanel(right,kind);self.detail.pack(fill='both',expand=True)
        bottom=ttk.Frame(self.frame,style='Footer.TFrame',padding=(14,0,14,12));bottom.grid(row=2,column=0,sticky='ew')
        ttk.Separator(bottom,orient='horizontal').pack(fill='x',pady=(0,8))
        pager=ttk.Frame(bottom,style='Footer.TFrame');pager.pack(fill='x')
        ttk.Button(pager,text='上一页',style='Secondary.TButton',command=lambda:self.move(-1)).pack(side='left',padx=(0,6))
        ttk.Button(pager,text='下一页',style='Secondary.TButton',command=lambda:self.move(1)).pack(side='left')
        self.status=tk.StringVar(value='正在准备数据库…');ttk.Label(pager,textvariable=self.status,style='Status.TLabel').pack(side='left',padx=12)
        self.query.trace_add('write',self.changed)
    def _set_xview(self,*args):
        self.xscrollbar.set(*args)
        self.frame.after_idle(self._position_result_separators)
    def _scroll_x(self,*args):
        self.tree.xview(*args)
        self._position_result_separators()
    def _horizontal_wheel(self,event):
        number=getattr(event,'num',None)
        delta=getattr(event,'delta',0)
        if number == 4:
            step=-3
        elif number == 5:
            step=3
        elif delta:
            step=-1 if delta > 0 else 1
        else:
            return 'break'
        self.tree.xview_scroll(step,'units')
        self._position_result_separators()
        return 'break'
    def _position_result_separators(self):
        if not self.result_separators or not self.tree.winfo_exists():return
        self.tree.update_idletasks()
        viewport=max(1,self.tree.winfo_width())
        total=sum(int(self.tree.column(column,'width')) for column in ('nameZh','nameEn','source'))
        first=self.tree.xview()[0]
        offset=first*total
        for separator,boundary in zip(self.result_separators,(250,600)):
            x=round(boundary-offset)
            if 0 <= x < viewport:
                separator.place(x=x,y=0,width=1,height=max(1,self.tree.winfo_height()))
            else:
                separator.place_forget()
    def changed(self,*args):
        self.page=1
        if self.debounce:self.frame.after_cancel(self.debounce)
        self.debounce=self.frame.after(250,self.search)
    def move(self,direction):
        self.page=max(1,min(self.pages,self.page+direction));self.search()
    def filters(self):
        def done(result):
            self.sources['values']=['全部来源']+result.get('sources',[]);self.branches['values']=['全部分支']+result.get('branches',[]);self.search()
        self.app.submit(lambda:self.app.store.filters(self.kind),done,self.fail)
    def search(self):
        self.debounce=None
        if not self.app.ready:return
        self.generation+=1;generation=self.generation
        args=dict(q=self.query.get(),mode=self.modes.get(self.query_mode.get(),'make'),source='' if self.source.get()=='全部来源' else self.source.get(),branch='' if self.branch.get()=='全部分支' else self.branch.get(),page=self.page,page_size=20)
        self.status.set('查询中…')
        def done(result):
            if generation!=self.generation:return
            self.tree.delete(*self.tree.get_children());self.rows={}
            for n,row in enumerate(result['rows']):
                key=str(n);self.rows[key]=row['key']
                name_zh=str(row.get('nameZh') or '—')
                name_en=str(row.get('nameEn') or row.get('id') or '—')
                source=str(row.get('source') or '未标注')
                self.tree.insert('', 'end',iid=key,values=(name_zh,name_en,source),tags=('row_alt' if n%2 else 'row_base',))
            self.result_count.set(f"{result['total']:,} 条")
            self.pages=max(1,result.get('pages',1));self.status.set(f"第 {self.page}/{self.pages} 页 · 每页20条")
        self.app.submit(lambda:self.app.store.query(self.kind,**args),done,self.fail)
    def select(self,event=None):
        selected=self.tree.selection()
        if not selected:return
        key=self.rows[selected[0]];self.detail_generation+=1;generation=self.detail_generation
        def done(value):
            if generation!=self.detail_generation:return
            self.detail.show(value)
        self.app.submit(lambda:self.app.store.detail(self.kind,key),done,self.fail)
    def fail(self,error):self.status.set('失败：'+str(error))
    def update(self):
        self.app.start_scan((self.kind,))


class Application:
    def __init__(self,root,*,paths=None,prompt_for_settings=True):
        self.root=root;self.ready=False;self.events=queue.Queue();self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=3)
        self.paths=(paths or RuntimePaths.current(ROOT)).ensure()
        self.prompt_for_settings=prompt_for_settings;self.scan_busy=False;self.settings_dialog=None
        self.settings_error=''
        try:self.sources=load_settings(self.paths.settings)
        except ValueError as error:self.sources=SourceSettings();self.settings_error=str(error)
        self.style=configure_style(root);root.configure(background=PALETTE['background'])
        self.store=Store(self.paths.data/'query.sqlite3');root.title(TITLE);root.geometry('1440x820');root.minsize(1100,620)
        try:root.iconbitmap(str(self.paths.resources/'assets/recipe_mascot.ico'))
        except tk.TclError:pass
        self.shell=ttk.Frame(root,style='App.TFrame');self.shell.pack(fill='both',expand=True)
        self.shell.grid_columnconfigure(0,weight=1);self.shell.grid_rowconfigure(1,weight=1)
        header=ttk.Frame(self.shell,style='Header.TFrame',padding=(22,13));header.grid(row=0,column=0,sticky='ew')
        ttk.Label(header,text=TITLE,style='AppTitle.TLabel').pack(side='left')
        self.settings_button=ttk.Button(header,text='游戏与 MOD 设置',style='Secondary.TButton',command=self.open_settings,state='disabled')
        self.settings_button.pack(side='right')
        ttk.Button(header,text='操作手册',style='Secondary.TButton',command=self.open_manual).pack(side='right',padx=10)
        notebook=ttk.Notebook(self.shell);notebook.grid(row=1,column=0,sticky='nsew',padx=14,pady=(10,8))
        self.sections=[Section(self,notebook,'recipes','配方查询'),Section(self,notebook,'crops','种植指南')]
        self.update_footer=ttk.Frame(self.shell,style='UpdateFooter.TFrame',padding=(10,7))
        self.update_footer.grid(row=2,column=0,sticky='ew',padx=14,pady=(0,12))
        self.update_notice_var=tk.StringVar(value='本次运行暂无更新')
        self.update_notice_label=ttk.Label(self.update_footer,textvariable=self.update_notice_var,style='NeutralNotice.TLabel',anchor='w',justify='left',wraplength=900)
        self.update_notice_label.pack(fill='x')
        self.update_footer.bind('<Configure>',lambda e:self.update_notice_label.configure(wraplength=max(150,e.width-42)))
        root.after(50,self.poll);root.protocol('WM_DELETE_WINDOW',self.close)
        self.submit(lambda:self.store.ensure_indexes(self.paths.data),self.initialized,self.initialization_failed)

    def set_update_notice(self,text,style):
        self.update_notice_var.set(text);self.update_notice_label.configure(style=style)

    def initialized(self,_):
        self.ready=True;self.settings_button.configure(state='normal')
        for section in self.sections:section.filters()
        if not self.prompt_for_settings:return
        if not self.sources.game:
            self.set_update_notice(self.settings_error or '首次使用：请选择游戏目录，保存后自动扫描原版及常用 MOD 目录。','InfoNotice.TLabel')
            self.root.after(100,self.open_settings)
        else:
            kinds=pending_kinds(self.sources,self.paths.data)
            if kinds:self.root.after(100,lambda:self.start_scan(kinds))

    def initialization_failed(self,error):
        logging.error('Database initialization failed: %s',error)
        self.ready=True;self.settings_button.configure(state='normal')
        self.set_update_notice('索引准备失败：'+str(error),'ErrorNotice.TLabel')

    def open_settings(self):
        if self.scan_busy or not self.ready:return
        if self.settings_dialog is not None and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift();return
        from source_dialog import SourceDialog
        self.settings_dialog=SourceDialog(self)

    def open_manual(self):
        path=self.paths.resources/'docs/操作手册.html'
        if path.is_file():os.startfile(str(path))
        else:messagebox.showinfo(TITLE,'请打开发行包中的“操作手册.html”。',parent=self.root)

    def open_data_folder(self):
        os.startfile(str(self.paths.home))

    def _set_busy(self,value):
        self.scan_busy=value
        state='disabled' if value else 'normal'
        self.settings_button.configure(state=state)
        for section in self.sections:section.update_button.configure(state=state)

    def start_scan(self,kinds):
        if self.scan_busy or not self.ready:return
        try:settings=validate_settings(self.sources)
        except (OSError,ValueError) as error:
            self.set_update_notice('更新失败：'+str(error),'ErrorNotice.TLabel');return
        self._set_busy(True)
        self.set_update_notice('正在更新：按已选目录读取文件，首次建立索引可能需要一些时间…','InfoNotice.TLabel')
        for section in self.sections:
            if section.kind in kinds:section.status.set('正在后台扫描，仍可查询已有数据…')
        results={}
        def work():
            mod_paths=resolved_mod_paths(settings)
            for kind in kinds:results[kind]=scan_dataset(kind,settings,self.paths,self.store,mod_paths=mod_paths)
            return results
        def refresh_sections():
            for section in self.sections:
                if section.kind in results:
                    section.page=1;section.source.set('全部来源');section.branch.set('全部分支')
                    section.detail_generation+=1;section.detail.show(None);section.filters()
                elif section.kind in kinds:section.status.set('更新未完成，可重新尝试')
        def done(values):
            self._set_busy(False);refresh_sections()
            text='；'.join(format_update_notice(kind,values[kind]) for kind in kinds)
            error_count=sum(len(value.get('errors',[])) for value in values.values())
            empty_mods=bool(settings.mod_paths) and all(value.get('modSourceCount',1)==0 for value in values.values())
            if error_count:text+=f'；有 {error_count} 项读取/解析问题，详见数据目录中的扫描记录。'
            if empty_mods:text+='；所选 MOD 路径未发现 media 目录，请检查是否已下载完成。'
            self.set_update_notice(text,'InfoNotice.TLabel' if error_count or empty_mods else 'SuccessNotice.TLabel')
        def fail(error):
            logging.error('Scan failed: %s',error)
            self._set_busy(False);refresh_sections()
            self.set_update_notice('更新失败：'+str(error),'ErrorNotice.TLabel')
        self.submit(work,done,fail)

    def submit(self,work,done,fail):
        future=self.pool.submit(work)
        def callback(f):
            try:self.events.put((done,f.result()))
            except Exception as error:self.events.put((fail,error))
        future.add_done_callback(callback)
    def poll(self):
        try:
            for _ in range(20):
                callback,value=self.events.get_nowait();callback(value)
        except queue.Empty:pass
        self.root.after(50,self.poll)
    def close(self):
        if self.scan_busy:
            self.set_update_notice('正在写入索引，请等待本次更新结束后再关闭窗口。','InfoNotice.TLabel');return
        self.pool.shutdown(wait=False,cancel_futures=True);self.root.destroy()


if __name__=='__main__':
    from desktop_entry import main
    raise SystemExit(main())
