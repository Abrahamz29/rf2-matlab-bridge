# R1: Quell-Initialszene und verbleibende Runtime-Controls

Stand: 2026-12-05. Lokale Quellen sind die R1-TGM, das gepinnte
ModMode-Disassembly, `runtime_r1_source_scene.py`,
`runtime_r1_initial_control_layout.py` und der 16-Schritt-Capture
`tyres/output/reconstruction/r1-linked-runtime16-20261205-run2`.

Die Startszene ist als `R1OperatingPoint` mit expliziter flacher
Zwei-Dreieck-Geometrie, Material-IDs, Primitive-Flags, Druck,
Temperatur, Deflection, Geschwindigkeit, Slip und Physikflags
modelliert. Die beiden Dreiecke haben Y=0 und X/Z-Grenzen ±10⁷ m.
Primitive-Pointer sind administrative Bindungen an den verglichenen
Native-Adressraum. Die Source-BVH baut aus dem TGM-Lookup 504
Initialsegmente, 495 Knoten und beide 504er Slotmaps. Gegen das
separate Initial-BVH-Paket passen 24.192/24.192 Segmentbytes; gegen
das echte native `segment_bvh.bin` vom Lauf am 5. Dezember stimmen
495er Topologie und beide 504er Maps exakt
(`r1-source-scene-native-tree-root-review-20261205.json`).

Der initiale 0x1408-Byte-Runtime-Header wird zunächst genullt. Acht
Sektorlisten entstehen als `(9*sector+j)%72` für j=0..9. Aus TGM und
dem angegebenen Betriebspunkt stammen Ring, Gas, acht gewichtete
Sektortemperaturen, deren Normierer, 504er Poolgröße, initiale
Cachekapazität, Roughness, erster History-Degradationswert,
History-Ursprung, Emissivität, Gasfaktor und drei Physikflags. Der
thermische Referenzradius `+0x718 = 0.375 m`, History-Rate und die
vier Cp-Randwerte sind derzeit ausdrücklich deklarierte
Szenen-/Konstruktor-Eingaben. `+0x718` wird im Wärme-Update für die
Geschwindigkeitsskala verwendet; seine Herkunft aus der TGM ist
noch nicht bewiesen. Der Nennradius der Hubpose beträgt getrennt
`0.325 m`.

Nur **10** 8-Byte-Lanes bleiben aus dem alten Capture als
Initial-Control-Adapter: fünf Adressbindungen (`+0x708`, `+0xd70`,
`+0xdd8`, `+0xde0`, `+0x1248`), zwei Koeffizienten der
21-Werte-Oberflächentabelle (`+0x9a8`, `+0x9b0`) und drei noch
ungeklärte Patch-Umfeldwerte (`+0x11c0`, `+0x11c8`, `+0x11d0`; genaue
Offsets in `REQUIRED_LANES`). Die 13 PatchV1-Achsenkontrollen
`+0x11d8..+0x1238` werden nun aus den elf TGM-PatchV1-R-Headern
berechnet und gegen beide R1-Nativeinstiege bitweise bestätigt. Der
alte 0%-Slip-Heldout deckte speziell das zuvor fehlende `+0x1238`
auf; dessen eingefrorenes Ergebnis bleibt 1/16, die nachträgliche
Reparatur ergibt separat 16/16. Siehe
`r1-heldout04-branch-and-cache-repair-20261205.md`. Die Material- und Terrain-Deskriptorbytes bleiben
ebenfalls einmalige Initialeingaben; ihre vollständige Konstruktion
aus TGM/definierter Szene ist die nächste Producer-Grenze. Native
Force-Leave-Werte werden nicht als Initialparameter gelesen: die
statischen neun Materialblöcke stammen aus Force-Enter.

Der Kontrollbedarf wurde mit Einzel-Nullimpulsen und einem
16-Schritt-Sparse-Header-Vergleich eingegrenzt. Der spärliche Header
liefert in diesem R1-Betriebspunkt alle 16 physikalischen Zustände
exakt wie der volle Header (`r1-initial-header-neutral-20261205-run2-v7.json`);
die neuere Engine mit Source-Sektor/BVH erreicht separat 16/16
bitweise Native-Parität
(`r1-independent-engine-native16-source-scene-controls-final-20261205-run2.json`).
Die Sensitivitätsprüfung ist auf diese Szene begrenzt. Ein anderer
Druck-/Temperaturbereich kann weitere Constructor-/Cp-Felder
benötigen.

Der Kontakt-Heldout 0.04 m/20 m/s/0 % Slip wurde anschließend nativ
aufgenommen. Seine eingefrorene Vorhersage erreichte nur 1/16 volle
Schritte; eine spätere PatchV1-/Cache-Reparatur erreichte separat
16/16. Die zeitliche Trennung und die Ursache sind in
`r1-heldout04-branch-and-cache-repair-20261205.md` dokumentiert.
Der dritte Betriebspunkt 0.045 m/20 m/s/25 % Slip ist prospektiv
eingefroren und hat noch keinen nativen Lauf; siehe
`r1-heldout045-slip25-capture-plan-20261205.md`.
