# Von Gelände und Kontaktzustand zu den Reibungseingängen

`tyres/reconstruction/runtime_contact_friction.py` verbindet die belegten
Geländekanäle mit dem vorhandenen Reibwertmischer. Es ersetzt unbekannte
Eingänge nicht durch angepasste Konstanten.

```mermaid
flowchart LR
  A[Drei RGBA-Vertices und gecachte Dreieckskoeffizienten] --> B[Integergewichte und vier normierte Kanäle]
  B --> C[Nässe, Feuchte, Rillenanteil und Bodentemperatur]
  C --> D[Vier Kurvengewichte und effektiver Flächenfaktor]
  E[Kontaktalterung und Degradationstabelle] --> F[Basisfaktor B]
  C --> F
  D --> G[Statische und gleitende Adhäsionsskalierung]
  F --> G
  F --> H[Druckkorrektur und Reibwertmischung]
  D --> H
  G --> I[Borstenhistorie]
  I --> H
```

`normalized_terrain_channels` verwendet den projizierten mittleren
Geometriepunkt, zwei unabhängig begrenzte Integergewichte und drei
Vier-Byte-Farbwerte. Die Skala ist16843009; Multiplikationen und Summen
laufen als uint32 über. Erst danach werden die vier Ergebnisse in double
normalisiert. Eine gewöhnliche gleitkommagenaue baryzentrische Mischung wäre
ein anderes Verfahren. Die explizite Umwandlungsannahme ist nearest-even;
der laufende native MXCSR wurde bislang nicht erfasst.

`contact_friction_inputs` liefert alle Zwischenwerte: Wasseranteil,
Sättigung, Feuchte und Nässe, Rilleneinfluss, Bodentemperatur, effektiven
Flächenfaktor, interpolierte Degradation sowie die vier Kurvengewichte.
Die Materialtemperatur wird mit der Bodentemperatur gemischt. Für den
Degradationswert werden zwei benachbarte Einträge benötigt; fehlende Einträge
werden nicht extrapoliert oder durch Randwerte ersetzt.

Aus dem Basisfaktor B und den Gelände-/Kurvengewichten entstehen die
Adhäsionsskalierungen für die Borstenhistorie. `mix_inputs` ist direkt mit
`runtime_friction.mix_coefficients` kompatibel. Oberflächenindex0 blendet
bei Nässe zwischen den ersten beiden Oberflächensätzen; andere Indizes wählen
ihren Satz direkt. Die globale Quelleninitialisierung dieser Felder bleibt
von der kontaktabhängigen Berechnung getrennt.

Sechs gezielte Tests prüfen trockene und gesättigte Bedingungen, Degradation,
Oberflächenauswahl, die Verbindung zum Reibwertmischer, uint32-Überlauf und
die durch ASM belegte Reihenfolge der Projektionsadditionen. Das ist noch
keine native Gesamtvalidierung von Reibkräften oder Wärmeentwicklung.

Quellen: `references/rf2-reconstruction/runtime-contact-friction-inputs.md`
und `runtime-terrain-channels.md`, ModMode989870 C und ASM, geprüft2026-11-22.

Die optionale Aufnahme `--runtime-contacts --runtime-friction-cache` erfasst
die belegten Eingabefelder und prüft Cachegrenzen, Permutation und Zeiger.
Kontaktfeld62 ist ein Cacheindex, kein Oberflächenindex; die tatsächliche
Oberflächenwahl kommt aus Terrainfeld58. Bei einem veralteten Cacheindex
sucht der Leser wie der native Code begrenzt nach dem Primitive-Zeiger.
Unaufgelöste Zuordnungen erhalten keine erfundenen Terrainwerte.
Die reale R1-Aufnahme ordnete58 Kontakte zu:51 direkte Treffer und7 belegte
Umleitungen. Das validiert die Aufnahme und Eingangszuordnung, noch keine
Reibkraft. Ergebnis: `references/rf2-reconstruction/r1-native-friction-cache-summary.json`.
