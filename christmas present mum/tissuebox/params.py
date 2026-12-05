"""Alle einstellbaren Parameter der Taschentuchbox (Einheit: mm)."""
from dataclasses import dataclass, asdict


@dataclass
class Params:
    # --- Material -------------------------------------------------------
    thickness: float = 3.0       # Materialstärke (Sperrholz/MDF) in mm  <-- HIER anpassen
    kerf: float = 0.10           # Laser-Schnittbreite; Konturen werden um kerf/2 nach aussen versetzt
    fit: float = 0.0             # zusätzliches Spiel pro Zinkenflanke (>=0). 0 = nominal passend
    lid_thickness: float = 0.0   # Deckeldicke; 0 = wie thickness. Dünner => Spiel in der Führung

    # --- Nasen (Zapfen) ---------------------------------------------------
    tabs_long: int = 2           # Nasen am Boden pro lange Wand (vorn/hinten); Aussparungen im Boden sind zum Rand offen
    tabs_short: int = 1          # Nasen am Boden pro kurze Wand (links/rechts)
    tab_w_v: float = 34.0        # Höhe der Nase an den senkrechten Kanten der kurzen Wände (gewölbt)
    tab_w_b: float = 30.0        # Breite der Nase am Boden
    tabs_top: int = 3            # Nasen oben an den langen Wänden (stecken in Schlitzen von Leiste A, unsichtbar)
    tab_w_top: float = 24.0      # Breite dieser Nasen
    nose_curve: float = -1.0     # Wölbung der Wand-Nasen ausserhalb der langen Wand (-1 = so hoch wie der Überstand)

    # --- Überstand --------------------------------------------------------
    inset_x: float = 3.0         # kurze Wände (links/rechts) sitzen so weit vom Ende zurück
    inset_y: float = 3.0         # lange Wände (vorn/hinten) sitzen so weit von der Seite zurück

    # --- Schiebedeckel ------------------------------------------------------
    rail_overlap: float = 6.0    # wie weit die Führungsleisten den Deckelrand übergreifen
    lid_play_x: float = 0.3      # Spiel Deckel <-> Anschlag
    lid_play_y: float = 0.15     # Seitenspiel je Seite
    snap: float = 0.5            # Höhe der Rastnasen (0 = ohne Schnapper)
    arm_len: float = 28.0        # Länge der Federarme im Deckel
    arm_w: float = 3.0           # Breite der Federarme
    slit_w: float = 1.0          # Schlitzbreite neben dem Federarm

    # --- Taschentuchpackung (Maximalmasse der deutschen Box) -----------
    tissue_l: float = 240.0      # Länge   (23-24 cm -> Max 24 cm)
    tissue_w: float = 120.0      # Breite  (11.5-12 cm -> Max 12 cm)
    tissue_h: float = 65.0       # Höhe    (6.5 cm)
    tissue_l_min: float = 230.0  # kleinste Variante (nur für den Bericht)
    tissue_w_min: float = 115.0
    play: float = 1.5            # Luft rund um die Packung (pro Richtung gesamt)

    # --- Deckel ---------------------------------------------------------
    slot_len_ratio: float = 0.72  # Länge der Entnahmeöffnung relativ zur Deckellänge
    slot_w_ratio: float = 0.36    # Breite der Entnahmeöffnung relativ zur Deckelbreite

    # --- Dekor ----------------------------------------------------------
    text: str = "Frohe Weihnachten"
    font: str = ""               # optional: Pfad zu .ttf (Standard: DejaVu Serif Bold Italic)
    seed: int = 24               # Zufallsmuster der Schneeflöckchen

    # --- Laser / Layout -------------------------------------------------
    min_web: float = 1.2         # dünnster erlaubter Holzsteg in mm
    sheet_w: float = 600.0
    sheet_h: float = 300.0
    gap: float = 3.0             # Abstand der Teile auf dem Blatt

    # ----------------------------------------------------------------
    @property
    def inner_l(self): return self.tissue_l + self.play

    @property
    def inner_w(self): return self.tissue_w + self.play

    @property
    def inner_h(self): return self.tissue_h + self.play

    @property
    def outer_l(self): return self.inner_l + 2 * (self.thickness + self.inset_x)

    @property
    def outer_w(self): return self.inner_w + 2 * (self.thickness + self.inset_y)

    @property
    def nose_h(self):          # Bogenhöhe der Nasen, nie mehr als der Überstand
        return self.inset_y if self.nose_curve < 0 else min(self.nose_curve, self.inset_y)

    @property
    def wall_h(self): return self.thickness + self.inner_h    # Oberkante der langen Wände (Boden + Innenhöhe)

    @property
    def outer_h(self): return self.wall_h + 3 * self.thickness  # + Leiste A, Abstandsleiste C, Leiste B

    @property
    def lid_t(self): return self.lid_thickness if self.lid_thickness > 0 else self.thickness

    @property
    def finger_eff(self):      # nur für den Testcoupon
        return min(14.0, max(8.0, 3.0 * self.thickness))

    def validate(self):
        if self.thickness < 1.0 or self.thickness > 12.0:
            raise ValueError("thickness muss zwischen 1 und 12 mm liegen")
        if self.fit < 0:
            raise ValueError("fit muss >= 0 sein (Presspassung über kerf einstellen)")
        if self.lid_t > self.thickness:
            raise ValueError("lid_thickness darf nicht grösser als thickness sein")
        if self.tabs_short < 1 or self.tabs_top < 1 or self.tabs_long < 1:
            raise ValueError("mindestens eine Nase pro Kante")
        if self.inset_x < 0 or self.inset_y < 0:
            raise ValueError("inset_x/inset_y muessen >= 0 sein")
        if self.kerf < 0 or self.kerf > 0.5:
            raise ValueError("kerf unplausibel (0 .. 0.5 mm)")

    def as_dict(self):
        d = asdict(self)
        d.update(inner=(self.inner_l, self.inner_w, self.inner_h),
                 outer=(self.outer_l, self.outer_w, self.outer_h),
                 finger_eff=self.finger_eff)
        return d
