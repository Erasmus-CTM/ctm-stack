#!/usr/bin/env python3
"""Stage runtime-v3: the extension's _extensions/ctm-stack/stage-native.py."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parents[1] / '_extensions/ctm-stack/stage-native.py'), run_name='__main__')
