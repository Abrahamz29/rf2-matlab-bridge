"""Prepare a cold-build source using the native TGM material-reader defaults."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from tyres.reconstruction.tgm_input import load_tgm, strict_numbers


MATERIAL_FIELDS = {"BulkMaterial", "TreadMaterial", "PlyMaterial"}
GENERATED_SECTIONS = {"LookupData", "LookupV2", "PatchV1"}
MATERIAL_ROW = re.compile(rb"^([ \t]*\w+[ \t]*=[ \t]*\()([^()\r\n]*)(\)[^\r\n]*(?:\r?\n)?)$")
NUMBER_TOKEN = re.compile(rb"([ \t]*)([^ \t]+)([ \t]*)")


def normalize(source, destination):
    model = load_tgm(source).require_valid()
    raw = Path(model.source).read_bytes()
    if hashlib.sha256(raw).hexdigest() != model.sha256:
        raise ValueError("Source TGM changed during validation")
    lines = raw.splitlines(keepends=True)
    changes = []
    for node in model.nodes:
        for field in node.fields:
            if field.key not in MATERIAL_FIELDS or field.values[4] >= 0.0:
                continue
            row = MATERIAL_ROW.fullmatch(lines[field.line - 1])
            if row is None or strict_numbers(f"({row[2].decode('ascii')})", 7) != field.values:
                raise ValueError(f"Material row differs from validated input at line {field.line}")
            values = row[2].split(b",")
            default = NUMBER_TOKEN.fullmatch(values[4])
            changes.append(dict(line=field.line, field=field.key, originalToken=default[2].decode("ascii")))
            # The native reader substitutes 1.0 at each negative knot before interpolation.
            values[4] = default[1] + b"1" + default[3]
            lines[field.line - 1] = row[1] + b",".join(values) + row[3]
    ends = [section.line - 1 for section in model.sections[1:]] + [len(lines)]
    sections = zip(model.sections, ends, strict=True)
    output = list(lines[:model.sections[0].line - 1])
    removed = []
    for section, stop in sections:
        if section.name in GENERATED_SECTIONS:
            removed.append(section.name)
        else:
            output.extend(lines[section.line - 1:stop])
    data = b"".join(output)
    with Path(destination).open("xb") as file:
        file.write(data)
    return dict(sourceSha256=model.sha256, outputSha256=hashlib.sha256(data).hexdigest(),
                removedSections=removed, materialDefaults=changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(normalize(args.source, args.destination), indent=2))


if __name__ == "__main__":
    main()
