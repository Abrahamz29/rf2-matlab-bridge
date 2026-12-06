"""Published fixed-control equilibria, indexed by the actual physical inputs."""
from dataclasses import dataclass
import weakref


@dataclass(frozen=True)
class PublishedEquilibrium:
    link: dict
    ordinal: int


class PublishedEquilibria:
    """Keep links, never another job's coordinates, inverse or serialized cache."""
    def __init__(self):
        self.owner = self.tip = None
        self.equations = {}
        self.unloaded = {}

    def remember(self, session, path, report, report_sha):
        previous = report["provenance"]["previous"]
        ordinal = report["ordinal"]
        if (self.owner is None or self.owner() is not session or
                self.tip != (ordinal - 1, previous)):
            self.equations.clear()
            self.unloaded.clear()
        self.owner = weakref.ref(session)
        link = dict(report=str(path), reportSha256=report_sha,
                    manifestSha256=report["checkpointManifestSha256"])
        self.tip = ordinal, link
        diag = report.get("equilibrium", {})
        if (not report.get("complete") or diag.get("selected") != "equilibrium"
                or report["provenance"].get("positionBranch") != "certified_patch_equilibrium"):
            return
        published = PublishedEquilibrium(link, ordinal)
        self.equations[diag["staticCoefficientsSha256"]] = published
        if diag.get("unloadedEquationSha256"):
            self.unloaded[diag["unloadedEquationSha256"]] = published

    def find(self, session, entry, digest, *, unloaded=False):
        ordinal = entry.provenance["ordinal"]
        if (self.owner is None or self.owner() is not session or
                self.tip != (ordinal - 1, entry.provenance["previous"])):
            return None
        source = (self.unloaded if unloaded else self.equations).get(digest)
        if source is None:
            return None
        try:
            prior = session.terminal(source.link["report"], expected_link=source.link)
        except FileNotFoundError:
            # An optional, older start may already have been pruned on disk.
            # Normal entry admission still authenticates the required ancestors.
            return None
        return source, prior.state["positions"]
