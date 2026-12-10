import os
import sys
from pathlib import Path
checkout, root = (Path(a).resolve() for a in sys.argv[1:])
sys.path.insert(0, str(checkout))
os.environ.update(HERMES_HOME=str(root / 'cwd-control-profile'), HERMES_RUNTIME_DIR=str(root / 'cwd-control-runtime'),
                  PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
import pytest
class WinPwdControl:
    @pytest.fixture(autouse=True)
    def _windows_path_conversion(self, monkeypatch):
        from tools import terminal_tool
        original = terminal_tool.terminal_tool
        def normalized(command, *args, **kwargs):
            return original('pwd -W' if command == 'pwd' else command, *args, **kwargs)
        monkeypatch.setattr(terminal_tool, 'terminal_tool', normalized)
sys.exit(pytest.main(['-q', '--tb=short', '--junitxml', str(root / 'cwd-control.xml'),
                      str(checkout / 'tests/tools/test_delegate_child_cwd.py')], plugins=[WinPwdControl()]))
