"""JSON boundary for tyreBuild, including typed Gaussian reduction traces."""
import argparse
import hashlib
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


def write_report(path, report, *, return_sha256=False):
    path = Path(path)
    if path.exists():
        raise FileExistsError('Refusing to overwrite an existing report')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False, default=_encode)
        stream.write('\n')
    digest = hashlib.sha256(temporary.read_bytes()).hexdigest() if return_sha256 else None
    temporary.replace(path)
    return digest


def live_grid_progress(path, report):
    status = path.with_suffix('.progress.json')
    temporary = status.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    checkpoint = args.out.with_suffix('.checkpoint')
    if args.out.exists() or checkpoint.exists():
        raise FileExistsError('Fresh report/checkpoint required')
    request = json.loads(args.request.read_text(encoding='utf-8-sig'))
    if 'solveMode' in request and request.get('kind') != 'qsa_full':
        raise ValueError('solveMode is only supported for qsa_full')
    if request.get('kind') == 'qsa_full':
        mode = request.get('solveMode', 'reference')
        if mode not in ('reference', 'fast'):
            raise ValueError('solveMode must be reference or fast')
        from tyres.reconstruction.tgm_input import load_tgm
        model = load_tgm(request['tgm']).require_valid()
        if any(len(axis) > 1 for axis in model.axes.values()):
            from tyres.tools.tyre_build_grid_full import build_grid_full
            report = build_grid_full(request, job=args.out.parent)
        else:
            from tyres.tools.tyre_build_full import build_full
            request.pop('solveMode', None)
            report = build_full(request, job=args.out.parent)
            report.update(solveModeRequested=mode, solveModeEffective='reference',
                          solveModeFallbackReason='fast_requires_finite_grid' if mode == 'fast' else '')
    elif request.get('kind') == 'qsa_grid_structure':
        from tyres.tools.tyre_build_grid import run_grid
        report = run_grid(request, checkpoint_dir=checkpoint,
                          progress=lambda report: live_grid_progress(args.out, report))
    else:
        report = run(request, checkpoint_dir=checkpoint)
    write_report(args.out, report)
    print(json.dumps({key: report[key] for key in ('status', 'structuralSteps', 'invocationSteps', 'elapsedSeconds')}))


if __name__ == '__main__':
    main()
