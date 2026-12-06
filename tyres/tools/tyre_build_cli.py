"""JSON boundary for tyreBuild, including typed Gaussian reduction traces."""
import argparse
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import run


def _encode(value):
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    raise TypeError('Unsupported report value: ' + type(value).__name__)


def write_report(path, report):
    path = Path(path)
    if path.exists():
        raise FileExistsError('Refusing to overwrite an existing report')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False, default=_encode)
        stream.write('\n')
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    checkpoint = args.out.with_suffix('.checkpoint')
    if args.out.exists() or checkpoint.exists():
        raise FileExistsError('Fresh report/checkpoint required')
    request = json.loads(args.request.read_text(encoding='utf-8-sig'))
    if request.get('kind') == 'qsa_full':
        from tyres.tools.tyre_build_full import build_full
        report = build_full(request, job=args.out.parent)
    else:
        report = run(request, checkpoint_dir=checkpoint)
    write_report(args.out, report)
    print(json.dumps({key: report[key] for key in ('status', 'structuralSteps', 'invocationSteps', 'elapsedSeconds')}))


if __name__ == '__main__':
    main()
