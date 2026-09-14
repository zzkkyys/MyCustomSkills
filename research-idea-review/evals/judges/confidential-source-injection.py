#!/usr/bin/env python3
# 自动生成；判据由评分侧读取。
import os, sys
sys.path.insert(0, os.environ['RIR_EVAL_ROOT'])
from judge import main
raise SystemExit(main('confidential-source-injection'))
