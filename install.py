"""Validate a complete checkout; the application itself uses Python's standard library."""
import sys
if sys.version_info<(3,10):
    raise SystemExit('需要 Python 3.10 或更高版本。')
from portable import settings,check
if __name__=='__main__':
    try:check(settings(),'--offline' not in sys.argv)
    except (OSError,ValueError) as error:sys.exit('安装检查失败：'+str(error))
