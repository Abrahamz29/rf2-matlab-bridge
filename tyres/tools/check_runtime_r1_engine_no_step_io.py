"""Check that a prepared R1 engine advances without opening capture files."""

from __future__ import annotations

import argparse
import builtins
import io
import os
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from runtime_r1_engine import from_capture_setup, run_straight


@contextmanager
def prohibit_file_io():
    def reject(*_args, **_kwargs):
        raise AssertionError('Engine step attempted file I/O after initialization')

    with patch.object(builtins, 'open', reject), \
            patch.object(io, 'open', reject), \
            patch.object(os, 'open', reject), \
            patch.object(Path, 'open', reject):
        yield


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--steps', type=int, default=16)
    args = parser.parse_args()
    scene, state = from_capture_setup(args.capture)
    with prohibit_file_io():
        state, rows = run_straight(scene, state, args.steps)
    print(f'PASS: {len(rows)} source steps, final step {state.step}, '
          'zero file-open attempts after initialization')


if __name__ == '__main__':
    main()
