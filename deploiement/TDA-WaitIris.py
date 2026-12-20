"""Wait until the container has applied its requested CPF merge file."""
import argparse
import subprocess
import sys
import time

CHECK = r'''import filecmp, os, sys
from pathlib import Path
source = os.environ.get("ISC_CPF_MERGE_FILE", "")
if not source:
    sys.exit(0)
marker = Path("/external/dur") / (source.replace("/", "^") + ".last_merge")
sys.exit(0 if Path(source).is_file() and marker.is_file() and filecmp.cmp(source, marker, shallow=False) else 1)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('container')
    parser.add_argument('--timeout', type=int, default=300)
    args = parser.parse_args()
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        try:
            result = subprocess.run(['docker', 'exec', args.container, '/usr/bin/python3', '-c', CHECK], capture_output=True, timeout=10)
            if result.returncode == 0:
                print('IRIS CPF merge is complete or not configured.')
                return 0
        except (OSError, subprocess.TimeoutExpired):
            pass
        time.sleep(2)
    print('IRIS CPF merge did not complete before timeout.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
