# Native Einstiegspunkte: rFactor 2 Mod Mode

Stand: 2026-11-22. Quelle: lokal installierte `C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe`, SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

Die lesende ASCII-Byte-Suche mit PE-Section-Zuordnung findet 17 relevante Zeichenketten. Vollständige Fundstellen stehen in `references/rf2-reconstruction/modmode-string-anchors.json`. Die virtuellen Adressen beziehen sich auf die bevorzugte ImageBase 0x140000000; ASLR kann Laufzeitadressen verschieben.

| Anker | Virtuelle Adressen |
|---|---|
| [LookupV2] | 0x140fe5708, 0x140fe6378 |
| [PatchV1] | 0x140fe55f8, 0x140fe6350 |
| [QuasiStaticAnalysis] | 0x140fe5450, 0x140fe5638 |
| DeflectionStepSize | 0x140fe63a8 |
| RotationSquaredExtrapolationRange | 0x140fe57a0 |
| CarcassTemperatureExtrapolationRange | 0x140fe57c8 |
| GaugePressureExtrapolationRange | 0x140fe57f0 |

Alle Fundstellen liegen in `.rdata`. Separate Zeichenketten mit Formatplatzhalter `%s` und ohne Platzhalter bieten Kandidaten für Schreib- und Lesepfade; diese Zuordnung ist eine Hypothese. Zeichenketten belegen weder ausgeführten Code noch Tabellenreihenfolge oder Interpolationsverfahren.

Nächster gezielter Analyseschritt: Referenzen auf die genannten Adressen bestimmen, umschließende Funktionen dekompilieren und Leser/Schreiber anhand ihrer Aufrufe und Speicherzugriffe nachweisen. Die erste Ghidra-Abfrage hat bisher keine Funktionsergebnisse geliefert. Keine Runtime-Instrumentierung wurde ausgeführt.
`python -B tyres/tools/rf2_binary_anchors.py "C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe" --out references/rf2-reconstruction/modmode-string-anchors.json` reproduziert das Inventar. Die ausstehende Ghidra-Abfrage wurde für diesen Checkpoint abgebrochen und die Sitzung geschlossen.
