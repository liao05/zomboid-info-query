import importlib.util
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('launcher',ROOT/'launch_recipe_tool.py')
launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)
with patch.object(launcher.subprocess,'Popen') as process,patch('webbrowser.open') as browser:
    assert launcher.main()==0
    process.assert_called_once()
    command=process.call_args.args[0]
    assert Path(command[1])==ROOT/'desktop_entry.py'
    assert 'app.py'!=Path(command[1]).name
    browser.assert_not_called()
raw=(ROOT/'start_recipe_tool.bat').read_bytes()
assert raw.isascii() and raw.count(b'\r\n')==raw.count(b'\n')
print('PASS native-window launcher, no browser or HTTP server, Windows CRLF')
