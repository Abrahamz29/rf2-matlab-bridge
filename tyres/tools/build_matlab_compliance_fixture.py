"""Export algorithm cross-language cases; not measured tyre equilibria."""
from dataclasses import asdict, is_dataclass
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_compliance import invert_compliance


def build():
    asymmetric = [[0.,2,0,0,0,1],[5,1,1,0,0,0],[0,3,8,1,0,0],
                  [0,0,2,9,1,0],[1,0,0,3,10,1],[0,1,0,0,2,11]]
    tied = [[float(r == c) for c in range(6)] for r in range(6)]
    tied[0][:2] = [2., 1.]; tied[1][:2] = [-2., 3.]
    late = [[float(r == c) for c in range(6)] for r in range(6)]
    late[-1] = late[-2][:]
    cases = [('asymmetric_row_swap', asymmetric), ('equal_magnitude_pivot', tied),
             ('late_singular', late), ('zero_singular', [[0.]*6 for _ in range(6)])]
    return dict(cases=[dict(name=name, matrix=matrix, expected=invert_compliance(matrix))
                       for name, matrix in cases],
                provenance='Synthetic solver cases, not native QSA equilibrium validation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists(): parser.error('Choose a new output path')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build(), default=lambda x: asdict(x) if is_dataclass(x) else x,
                                   indent=2, allow_nan=False)+'\n', encoding='utf-8')
