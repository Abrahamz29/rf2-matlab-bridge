"""Prepared index only: no forces, geometry, material or rotations are cached."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class AxisymmetricBulkTopology:
    nodes: tuple
    entries: object
    state_count: int

    @classmethod
    def prepare(cls, groups, state_count):
        if len(groups) != 8:
            raise ValueError('Eight prepared bulk groups required')
        seen = set(); entries = []; nodes = []
        for color, group in enumerate(groups):
            row = []
            for index, cell in enumerate(group):
                endpoints = cell.nodes
                if type(endpoints) is not tuple:
                    raise ValueError('Topology reuse requires immutable endpoint tuples')
                if len(endpoints) != 8 or any(not isinstance(i, int) or not 0 <= i < state_count for i in endpoints):
                    raise ValueError('Eight valid bulk endpoint indices required')
                if endpoints[0] in seen:
                    raise ValueError('Duplicate bulk cell')
                seen.add(endpoints[0]); row.append(endpoints)
                entries.append((endpoints[0], color, index))
            nodes.append(tuple(row))
        return cls(tuple(nodes), MappingProxyType({key: (color, index) for key, color, index in entries}), state_count)

    def validate(self, groups, state_count):
        # Check *all* cells, including inactive sectors, without re-reading eight
        # integer endpoints. replace(cell, tetra_records=...) preserves nodes.
        if state_count != self.state_count or len(groups) != len(self.nodes):
            raise ValueError('Prepared bulk topology dimensions changed')
        for group, nodes in zip(groups, self.nodes):
            if len(group) != len(nodes) or any(cell.nodes is not expected for cell, expected in zip(group, nodes)):
                raise ValueError('Prepared bulk topology endpoints changed')

    def index(self):
        return self.entries
