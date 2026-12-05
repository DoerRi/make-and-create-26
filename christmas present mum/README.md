# Taschentuchbox – Weihnachts-/Winterdesign (Lasercut)

Parametrisches Python-Projekt: erzeugt Laser-SVGs, ein 3D-Modell und prüft die Konstruierbarkeit.

**Bauform:** geschlossene Box (Boden + 4 Wände, wenige Nasen) mit **Schiebedeckel**. Zum Nachfüllen
Deckel zur Türseite (rechte Kurzwand) herausziehen, neue Packung einsetzen, Deckel wieder einschieben –
er rastet am Anschlag ein und ist nach oben formschlüssig gehalten (kann beim Tücherziehen nicht hochgehen).

## Benutzung

```bash
.venv/bin/python build.py                              # 3 mm Material, Blatt 600x300
.venv/bin/python build.py --thickness 4 --kerf 0.12    # andere Materialstärke
.venv/bin/python build.py --text "Für Mama" --sheet 300x200
.venv/bin/python build.py --help                       # alle Parameter
```
Neu aufsetzen: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`

Ergebnis in `output/<dicke>mm/`:

| Datei | Inhalt |
|---|---|
| `sheet_1.svg`, `sheet_2.svg` | alle Teile auf Blattgrösse gepackt – **das zum Lasern** |
| `panels/*.svg` | jedes Teil einzeln |
| `lid_test.svg` | **zuerst schneiden!** Miniatur der Deckelführung (Leisten + Deckel mit Schnapper) |
| `fit_test_coupon.svg` | Nasen-Passung mit 3 Kerf-Varianten |
| `assembly.stl` / `.obj` | 3D-Modell (obj: je Teil ein Objekt) |
| `preview_3d.png`, `preview_sheet_*.png` | Vorschau zusammengebaut / Explosion / Schnittplan |
| `report.txt` | Ergebnis aller Prüfungen |

## Teile (9)

| Teil | Funktion |
|---|---|
| `bottom` | Bodenplatte mit sauberem **rechteckigem Rand**; 6 geschlossene Löcher für die unteren Nasen aller vier Wände |
| `front`, `back` | lange Wände, volle Länge wie Boden/Deckel; an den Enden je ein geschlossener Schlitz für die Nase der kurzen Wand; unten 2 Nasen in den Boden (`--tabs-long`), oben 3 Nasen (`--tabs-top`) die in Leiste A stecken |
| `left` | kurze Wand (Anschlag des Deckels): je 1 Nase an beiden senkrechten Kanten (sitzt **mittig** an der Kante im Schlitz der langen Wand, Nasenende **gewölbt** und von aussen sichtbar, steht höchstens um den Überstand vor; `--nose-curve`) und 1 Nase unten (in den Boden) |
| `right` | Türwand, wie `left`, aber in der Mitte oben erhöht (trägt den Deckel) |
| `rail_a` | Leiste A: U-förmig, Auflage des Deckels; 6 **geschlossene** Schlitze für die oberen Nasen der langen Wände (von Leiste C abgedeckt, von aussen unsichtbar) |
| `rail_c` | schmale Abstandsleiste C: bildet den Kanal, hat Mulden für die Rastnasen |
| `rail_b` | Leiste B = gleiche Form wie A, hält den Deckel nach oben |
| `lid` | Deckel mit Entnahmeöffnung, Schneeflockenmuster, 2 Federarmen mit Rastnasen |

**Überstand:** Boden und Leisten/Deckel stehen ringsum über (Standard 3 mm): die langen Wände sind gegenüber den
Seitenkanten um `--inset-y` zurückgesetzt, die kurzen Wände gegenüber den Enden um `--inset-x`. Die langen Wände haben
dieselbe Länge wie Boden und Deckel. `--inset-x 0 --inset-y 0` = alles bündig.

## Aufbau

1. Linke und rechte Wand aufrecht auf den Tisch stellen.
2. Vorder- und Rückwand **seitlich** auf die Nasen der kurzen Wände schieben (Leim). Die beiden Nasen einer Wand laufen parallel, beide gehen gleichzeitig in ihre Schlitze. Es entsteht ein Wandring ohne Boden.
3. Den Wandring **von oben** auf die Bodenplatte setzen (Leim): alle unteren Nasen gehen gleichzeitig in die Bodenlöcher.
4. Leiste **A** von oben auf die Nasen der langen Wände stecken (Leim), dann **C**, dann **B** aufkleben. Aussenkanten bündig, offene Seite zur Türwand (rechts). **Keinen Leim in den Deckelkanal bringen.**
5. Deckel von der Türseite einschieben, bis er einrastet.

## SVG-Farben (Einheit mm)

- **rot** = schneiden (Kontur schon um kerf/2 versetzt, damit die Teile nominal gross werden)
- **blau** = Linie gravieren (Plakette, Ring um die Öffnung)
- **schwarz gefüllt** = Fläche gravieren (Text)

Schöne Seite nach oben legen: Gravur liegt auf der **Aussenseite**. Reihenfolge: Gravur → Ritzen → Schneiden.

## Masse

Innenraum für die grösste Packung (24 x 12 x 6,5 cm) + 1,5 mm Luft: 241,5 x 121,5 x 66,5 mm.
Aussen bei 3 mm Material und 3 mm Überstand: **253,5 x 133,5 x 78,5 mm** (die Höhe wächst um 3 Leistenlagen + Boden).
Kleinere Variante (23 x 11,5 cm) sitzt mit mehr Spiel. Andere Packung: `--tissue 235x118x62`.

## Materialstärke ändern

`--thickness` genügt: Nasen, Leisten, Aussenmasse, Dekor und Prüfungen passen sich an
(getestet mit 2, 3, 4 und 6 mm). Gemessene Dicke (Messschieber) eintragen, nicht die Nenndicke.

## Passung und Schnapper (wichtig: erst Test schneiden)

- **Kerf:** `fit_test_coupon.svg` schneiden, das Paar nehmen, das stramm hält; Wert als `--kerf` verwenden.
- **Deckelgleiten:** Der Kanal ist genauso hoch wie das Material, der Deckel ebenso dick → **kein vertikales Spiel**.
  Zu streng? Deckelkanten leicht anschleifen/mit Kerze wachsen, oder dünneres Material für den Deckel nehmen: `--lid-thickness 2.5`.
- **Schnapper:** Die Federarme im Deckel drücken mit einer Rastnase (`--snap`, Standard 0,5 mm) in eine Mulde der Leiste C.
  Rastet zu schwach → `--snap` erhöhen, klemmt/bricht → senken (0 = ohne Schnapper, dann hält nur Reibung).
  `lid_test.svg` (A, C, B aufeinanderkleben + Deckel) zeigt das im Kleinen.

## Was geprüft wird (`report.txt`)

1. Aussenmasse; 2. Packung (gross/klein) kollidiert in 3D mit keinem Teil, Entnahmeöffnung frei sichtbar;
3. keine Überschneidung (exaktes Schnittvolumen aller 36 Teilepaare); 4. Nasen füllen alle Kanten lückenlos;
5. Zusammenbau-Simulation Schritt für Schritt (Wandring seitlich, Ring von oben auf den Boden, Leisten von oben, Deckel von der Tür);
6. Deckel-Halt: hebt nicht ab, Anschlag, seitliche Führung, Schiebeweg frei;
7. Schnapper (Auslenkung, Dehnung des Federarms); 8. Nasenbreite; 9. keine losen Inseln/Stege < 1,2 mm; 10. Blattbedarf.

## FreeCAD-Modell (parametrisch)

`build.py` schreibt `output/<dicke>mm/freecad_data.json` (Parameter + Dekor). Daraus erzeugt `freecad/make_freecad.py`
ein FreeCAD-Dokument mit Spreadsheet **Params** – alle Masse sind per Ausdruck verknüpft:

```bash
FreeCADCmd freecad/make_freecad.py                       # erzeugt output/3mm/tissue_box.FCStd
TB_DATA=output/4mm/freecad_data.json TB_OUT=box4.FCStd FreeCADCmd freecad/make_freecad.py   # andere Datei/Ausgabe
```
oder in der FreeCAD-GUI: *Makro → Makros…* → `make_freecad.py` ausführen.

Im Modell: Werte im Spreadsheet `Params` ändern (Materialdicke, Packung, Nasenbreiten, Rastnase, Entnahmeöffnung …), dann
**Strg+R** (Recompute). Gruppe `Teile` = 9 fertige Teile, `Konstruktion` = Hilfskörper (ausgeblendet), `Dekor` = Schneeflocken
(statisch, passt nur zu den Ausgangsmassen – bei grösseren Änderungen ausblenden oder neu erzeugen).
Nicht im FreeCAD-Modell: Kerf-Kompensation und Gravuren (nur in den SVGs).

`.venv/bin/python freecad/selftest.py` prüft ohne FreeCAD, dass die Ausdrücke dieselben Teile ergeben wie das Python-Modell.

## Code

`tissuebox/params.py` Parameter · `geometry.py` Teile/Nasen/Deckel · `decor.py` Muster · `solid.py` 3D/Schnittvolumen ·
`checks.py` Prüfungen · `export.py` SVG/STL/Layout/Vorschau · `coupon.py` Testteile · `freecad/` FreeCAD-Generator + Selbsttest
