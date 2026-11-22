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

## Unterschied der ausgelieferten Programmdateien

Die Mod-Mode-Datei enthält eine `.bind`-Section und ihre `.text`-Bytes haben über 13.649.408 Bytes eine Shannon-Entropie von 7,99999 bit/byte. Eine beschränkte Suche nach RIP-relativen LEA-Byteformen zu den 17 Ankern liefert keine Kandidaten. Diese Beobachtungen sprechen für gepackten oder verschlüsselten On-disk-Code, beweisen aber keinen bestimmten Schutzmechanismus. Die Ghidra-Autoanalyse erzeugte zahlreiche unplausible externe Thunk-Ziele und lieferte noch keine belastbaren Reifenfunktionen. Dieser Import wurde aufgrund der neuen Befunde beendet.

Die ebenfalls installierte `rFactor2 Dedicated.exe` besitzt keine `.bind`-Section und eine `.text`-Entropie von 6,52415 bit/byte über 7.960.064 Bytes. Ihr SHA-256 ist `694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66`. Das separate Inventar `references/rf2-reconstruction/dedicated-string-anchors.json` enthält zehn relevante Anker, darunter `[LookupV2]` bei VA `0x140866618`.

Dedicated wird als alternativer statischer Untersuchungskandidat verwendet. Gleiche Version und passende Strings beweisen keine Codegleichheit mit Mod Mode; Erkenntnisse müssen später am regulär gestarteten tTool bestätigt werden. Keine Schutzfunktion wurde umgangen oder verändert.

## Dedicated: eingegrenzter Parserkandidat

`tyres/tools/rf2_pe_lea_candidates.py` reproduziert zehn RIP-relative LEA-Bytekandidaten zu sämtlichen zehn Dedicated-Ankern. Alle Kandidaten liegen in derselben PE-Runtime-Function-Spanne `0x1404f6300` bis exklusiv `0x1404f938c`. LookupV2 wird bei `0x1404f8c4d`, PatchV1 bei `0x1404f8df5` und DeflectionStepSize bei `0x1404f9070` adressiert. Das ist ein guter Einstiegspunkt für einen gemeinsamen TGM-Leser, bleibt bis zur Disassemblierungsprüfung jedoch eine Hypothese: Bytepattern belegen keine Instruktionsgrenzen und `.pdata` keine semantische Funktionsrolle.

Reproduktion:

```powershell
python -B tyres/tools/rf2_pe_lea_candidates.py "C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Dedicated.exe" --out references/rf2-reconstruction/dedicated-lea-candidates.json
```
