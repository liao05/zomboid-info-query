"""Entry point for both Python and the windowed Windows EXE."""
from __future__ import annotations

import argparse
from logging.handlers import RotatingFileHandler
import logging
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox

from app_paths import APP_VERSION, RuntimePaths, resource_root


def main():
    parser = argparse.ArgumentParser(description='僵毁信息查询')
    parser.add_argument('--self-test-report', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--self-test-home', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--self-test-sources', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--self-test-reopen', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    testing = args.self_test_report is not None
    if testing and not (args.self_test_home and args.self_test_sources):
        parser.error('self-test requires an isolated home and sources file')
    paths = RuntimePaths.current()
    if testing and not getattr(sys, 'frozen', False):
        paths = RuntimePaths(args.self_test_home.resolve(), resource_root())
    if testing and paths.home != args.self_test_home.resolve():
        parser.error('self-test requires an isolated LOCALAPPDATA directory')
    paths.ensure()
    handler = RotatingFileHandler(paths.logs / 'desktop.log', maxBytes=2 * 1024 * 1024, backupCount=2, encoding='utf-8')
    logging.basicConfig(level=logging.INFO, handlers=[handler], format='%(asctime)s %(levelname)s %(message)s', force=True)
    logging.info('Starting version=%s frozen=%s', APP_VERSION, bool(getattr(sys, 'frozen', False)))
    root = None
    exit_code = [0]
    try:
        from desktop_app import Application
        root = tk.Tk()
        def callback_error(kind, value, tb):
            logging.error('UI callback failed', exc_info=(kind, value, tb))
            if testing:
                from app_paths import write_json
                write_json(args.self_test_report, {'ok': False, 'error': str(value)})
                exit_code[0] = 1
                root.quit()
            else:
                messagebox.showerror('僵毁信息查询', '操作未完成：' + str(value) + '\n可在数据目录的 logs 中查看日志。', parent=root)
        root.report_callback_exception = callback_error
        app = Application(root, paths=paths, prompt_for_settings=not testing or args.self_test_reopen)
        if testing:
            from packaging_checks import run_checks
            run_checks(app, args, exit_code)
        root.mainloop()
        return exit_code[0]
    except Exception:
        logging.exception('Application failed')
        if testing:
            from app_paths import write_json
            write_json(args.self_test_report, {'ok': False, 'error': 'Application startup failed; see isolated log'})
        else:
            messagebox.showerror('僵毁信息查询', '启动失败，请查看日志：\n' + str(paths.logs / 'desktop.log'), parent=root)
        return 1
    finally:
        logging.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
