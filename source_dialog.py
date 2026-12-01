"""Choose a game root; discover common MOD folders with optional extra sources."""
from pathlib import Path
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from local_sources import SourceSettings, save_settings


def _wrapped_label(parent, **options):
    label = ttk.Label(parent, wraplength=700, **options)
    def resize(event):
        if event.widget is parent:
            label.configure(wraplength=max(160, event.width - 40))
    parent.bind('<Configure>', resize, add='+')
    return label


class SourceDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title('游戏与 MOD 设置')
        self.geometry('820x600')
        self.minsize(640, 540)
        self.transient(app.root)
        self.configure(background='#F1F4F2')
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        self.game = tk.StringVar(value=app.sources.game)
        self.auto_mods = tk.BooleanVar(value=app.sources.auto_mods)
        self.auto_check_text = tk.StringVar()
        self.auto_mods.trace_add('write', lambda *_: self._refresh_auto_check())
        ttk.Label(self, text='选择游戏目录，自动建立查询库', font=('Microsoft YaHei UI', 14, 'bold')).grid(
            row=0, column=0, sticky='w', padx=20, pady=(18, 5))
        _wrapped_label(self, text='只需选择游戏文件夹并保存，程序会自动读取配方与种植信息。').grid(
            row=1, column=0, sticky='ew', padx=20, pady=(0, 14))
        game_box = ttk.LabelFrame(self, text='游戏目录', padding=12)
        game_box.grid(row=2, column=0, sticky='ew', padx=20, pady=(0, 12))
        game_box.columnconfigure(0, weight=1)
        self.game_entry = ttk.Entry(game_box, textvariable=self.game)
        self.game_entry.grid(row=0, column=0, sticky='ew')
        ttk.Button(game_box, text='选择游戏文件夹', command=self.choose_game).grid(row=0, column=1, padx=(10, 0))
        _wrapped_label(game_box, text='选择 ProjectZomboid 文件夹即可，无需寻找里面的配方文件。').grid(
            row=1, column=0, columnspan=2, sticky='ew', pady=(8, 0))
        automatic = ttk.Frame(self, padding=(20, 0, 20, 12))
        automatic.grid(row=3, column=0, sticky='ew')
        automatic.columnconfigure(0, weight=1)
        self.auto_check = tk.Checkbutton(
            automatic, textvariable=self.auto_check_text, variable=self.auto_mods,
            command=self._refresh_auto_check, indicatoron=False, anchor='w',
            background='#F1F4F2', activebackground='#E4F1E9',
            foreground='#26332D', activeforeground='#234A39',
            selectcolor='#DCEBE2', relief='flat', bd=0, highlightthickness=0,
            padx=8, pady=5, font=('Microsoft YaHei UI', 10, 'bold'))
        self._refresh_auto_check()
        self.auto_check.grid(row=0, column=0, sticky='w')
        _wrapped_label(automatic, text='读取游戏所在 Steam 库的创意工坊和当前用户的 Zomboid/mods；已下载但未启用的 MOD 也会收录。').grid(
            row=1, column=0, sticky='ew', pady=(5, 0))
        mods_box = ttk.LabelFrame(self, text='补充 MOD 目录（通常留空）', padding=12)
        mods_box.grid(row=4, column=0, sticky='nsew', padx=20)
        mods_box.columnconfigure(0, weight=1)
        mods_box.rowconfigure(0, weight=1)
        self.folders = tk.Listbox(mods_box, selectmode='extended', exportselection=False, height=4,
                                  font=('Microsoft YaHei UI', 10), background='white',
                                  selectbackground='#356B55', relief='flat', highlightthickness=1,
                                  highlightbackground='#D3DDD6')
        self.folders.grid(row=0, column=0, sticky='nsew')
        yscroll = ttk.Scrollbar(mods_box, orient='vertical', command=self.folders.yview)
        yscroll.grid(row=0, column=1, sticky='ns')
        xscroll = ttk.Scrollbar(mods_box, orient='horizontal', command=self.folders.xview)
        xscroll.grid(row=1, column=0, sticky='ew')
        self.folders.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        for folder in app.sources.mod_paths:
            self.folders.insert('end', folder)
        buttons = ttk.Frame(mods_box)
        buttons.grid(row=2, column=0, sticky='w', pady=(8, 0))
        ttk.Button(buttons, text='添加 MOD 文件夹', command=self.choose_mod).pack(side='left')
        ttk.Button(buttons, text='移除所选', command=self.remove_selected).pack(side='left', padx=8)
        _wrapped_label(mods_box, text='其他 Steam 库或自定义位置可在这里补充，同一份文件自动去重。\n仅查原版：关闭自动查找，并将补充列表留空。',
                       justify='left').grid(row=3, column=0, sticky='ew', pady=(8, 0))
        footer = ttk.Frame(self, padding=(20, 14))
        footer.grid(row=5, column=0, sticky='ew')
        ttk.Button(footer, text='打开数据目录', command=app.open_data_folder).pack(side='left')
        self.save_button = ttk.Button(footer, text='保存并自动扫描', style='Accent.TButton', command=self.save)
        self.save_button.pack(side='right')
        ttk.Button(footer, text='取消', command=self.destroy).pack(side='right', padx=8)
        self.bind('<Escape>', lambda event: self.destroy())
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.grab_set()
        self.game_entry.focus_set()

    def _refresh_auto_check(self):
        self.auto_check_text.set(
            '✓ 自动查找常用 MOD 目录' if self.auto_mods.get()
            else '□ 不自动查找常用 MOD 目录')

    def choose_game(self):
        folder = filedialog.askdirectory(parent=self, title='选择 ProjectZomboid 游戏文件夹', mustexist=True)
        if folder:
            self.game.set(folder)

    def add_folder(self, folder):
        resolved = str(Path(folder).resolve())
        existing = {os.path.normcase(str(Path(p).resolve())) for p in self.folders.get(0, 'end')}
        if os.path.normcase(resolved) not in existing:
            self.folders.insert('end', resolved)

    def choose_mod(self):
        folder = filedialog.askdirectory(parent=self, title='选择补充 MOD 文件夹（可添加多个）', mustexist=True)
        if folder:
            self.add_folder(folder)

    def remove_selected(self):
        for index in reversed(self.folders.curselection()):
            self.folders.delete(index)

    def save(self):
        candidate = SourceSettings(self.game.get(), tuple(self.folders.get(0, 'end')), self.auto_mods.get())
        try:
            settings = save_settings(self.app.paths.settings, candidate)
        except (OSError, ValueError) as error:
            messagebox.showerror('路径设置未保存', str(error), parent=self)
            return
        self.app.sources = settings
        self.destroy()
        self.app.start_scan(('recipes', 'crops'))
