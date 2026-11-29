"""Add an inspectable query to a reconstructed runtime52 JSON artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from lookup_query import query_lookup, R1_BOUNDARY_POLICY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('table', type=Path)
    parser.add_argument('--query', nargs=3, type=float, required=True, metavar=('PA', 'K', 'RAD2_S2'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--contact-load-n',type=float,default=0.0)
    parser.add_argument('--boundary-policy', choices=[R1_BOUNDARY_POLICY],
                        help='Opt in to the exact captured R1 runtime clamp policy')
    args = parser.parse_args()
    if args.out.resolve() == args.table.resolve():
        parser.error('Output must not overwrite source table')
    data = args.table.read_bytes()
    document = json.loads(data)
    if args.out.resolve() == Path(document['source']).resolve():
        parser.error('Output must not overwrite source TGM')
    document['query'] = query_lookup(document, args.query,contact_load_n=args.contact_load_n,
                                     boundary_policy=args.boundary_policy)
    document['query_source'] = {'filename': args.table.name, 'sha256': hashlib.sha256(data).hexdigest()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(document['query']['corners'], indent=2))


if __name__ == '__main__':
    main()
