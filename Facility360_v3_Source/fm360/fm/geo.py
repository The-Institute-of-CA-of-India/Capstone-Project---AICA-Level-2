"""Goa geography helpers. Locality centroids are APPROXIMATE (demo only) - verify before field use."""
from __future__ import annotations

import math

# locality: (taluka, lat, lon, tag)   tag: coastal | industrial | urban | inland
LOCALITIES = {
    # Tiswadi
    "Panaji": ("Tiswadi", 15.4909, 73.8278, "urban"), "Dona Paula": ("Tiswadi", 15.4530, 73.8070, "coastal"),
    "Miramar": ("Tiswadi", 15.4830, 73.8090, "coastal"), "Ribandar": ("Tiswadi", 15.5050, 73.8660, "urban"),
    "Bambolim": ("Tiswadi", 15.4580, 73.8570, "urban"), "Taleigao": ("Tiswadi", 15.4600, 73.8330, "urban"),
    "Santa Cruz": ("Tiswadi", 15.4680, 73.8580, "urban"), "Old Goa": ("Tiswadi", 15.5010, 73.9110, "urban"),
    "Corlim": ("Tiswadi", 15.4650, 73.9100, "industrial"),
    # Bardez
    "Porvorim": ("Bardez", 15.5270, 73.8180, "urban"), "Mapusa": ("Bardez", 15.5937, 73.8087, "urban"),
    "Calangute": ("Bardez", 15.5440, 73.7553, "coastal"), "Candolim": ("Bardez", 15.5180, 73.7625, "coastal"),
    "Baga": ("Bardez", 15.5553, 73.7517, "coastal"), "Anjuna": ("Bardez", 15.5736, 73.7413, "coastal"),
    "Vagator": ("Bardez", 15.6005, 73.7351, "coastal"), "Arpora": ("Bardez", 15.5584, 73.7652, "coastal"),
    "Siolim": ("Bardez", 15.6130, 73.7660, "coastal"), "Assagao": ("Bardez", 15.5900, 73.7700, "urban"),
    "Saligao": ("Bardez", 15.5560, 73.7900, "urban"), "Nerul": ("Bardez", 15.5200, 73.7880, "urban"),
    "Pilerne": ("Bardez", 15.5450, 73.8040, "industrial"), "Colvale": ("Bardez", 15.6330, 73.8370, "industrial"),
    # Pernem
    "Pernem": ("Pernem", 15.7220, 73.7970, "inland"), "Mandrem": ("Pernem", 15.6560, 73.7140, "coastal"),
    "Morjim": ("Pernem", 15.6320, 73.7360, "coastal"), "Arambol": ("Pernem", 15.6870, 73.7040, "coastal"),
    # Bicholim / Sattari
    "Bicholim": ("Bicholim", 15.5890, 73.9500, "urban"), "Sanquelim": ("Bicholim", 15.5640, 74.0100, "inland"),
    "Valpoi": ("Sattari", 15.5330, 74.1360, "inland"), "Pissurlem": ("Sattari", 15.5300, 74.1000, "industrial"),
    # Ponda
    "Ponda": ("Ponda", 15.4020, 74.0150, "urban"), "Kundaim": ("Ponda", 15.4090, 73.9890, "industrial"),
    # Mormugao
    "Vasco da Gama": ("Mormugao", 15.3982, 73.8113, "urban"), "Dabolim": ("Mormugao", 15.3800, 73.8310, "urban"),
    "Bogmalo": ("Mormugao", 15.3700, 73.8350, "coastal"), "Cortalim": ("Mormugao", 15.3930, 73.9140, "inland"),
    "Sancoale": ("Mormugao", 15.3700, 73.8970, "industrial"), "Chicalim": ("Mormugao", 15.3770, 73.8470, "urban"),
    # Salcete
    "Margao": ("Salcete", 15.2832, 73.9862, "urban"), "Colva": ("Salcete", 15.2790, 73.9220, "coastal"),
    "Benaulim": ("Salcete", 15.2570, 73.9270, "coastal"), "Varca": ("Salcete", 15.2300, 73.9300, "coastal"),
    "Cavelossim": ("Salcete", 15.1750, 73.9420, "coastal"), "Majorda": ("Salcete", 15.3050, 73.9100, "coastal"),
    "Utorda": ("Salcete", 15.3260, 73.9040, "coastal"), "Verna": ("Salcete", 15.3350, 73.9370, "industrial"),
    "Fatorda": ("Salcete", 15.2900, 73.9700, "urban"), "Betalbatim": ("Salcete", 15.2850, 73.9150, "coastal"),
    "Cuncolim": ("Salcete", 15.1770, 73.9940, "industrial"),
    # South: Quepem, Sanguem, Canacona
    "Quepem": ("Quepem", 15.2130, 74.0760, "inland"), "Curchorem": ("Quepem", 15.2630, 74.1090, "urban"),
    "Sanguem": ("Sanguem", 15.2290, 74.1500, "inland"),
    "Chaudi": ("Canacona", 15.0070, 74.0480, "inland"), "Palolem": ("Canacona", 15.0100, 74.0230, "coastal"),
    "Agonda": ("Canacona", 15.0450, 73.9880, "coastal"), "Patnem": ("Canacona", 14.9930, 74.0220, "coastal"),
}
TALUKAS = sorted({v[0] for v in LOCALITIES.values()})
GOA_CENTER = (15.36, 74.00)

COMPANY_LOCATIONS = [   # the FM company's own offices / depots
    ("L1", "Head Office - Panaji", "Head Office", "Panaji", 15.4989, 73.8300),
    ("L2", "North Branch - Mapusa", "Branch", "Mapusa", 15.5910, 73.8100),
    ("L3", "South Branch - Margao", "Branch", "Margao", 15.2750, 73.9600),
    ("L4", "Harbour Branch - Vasco", "Branch", "Vasco da Gama", 15.3990, 73.8120),
    ("L5", "Training & Relief Depot - Ponda", "Depot", "Ponda", 15.4030, 74.0140),
]


def locality_info(name: str):
    """(taluka, lat, lon, tag) for a known locality (case-insensitive) or None."""
    for k, v in LOCALITIES.items():
        if k.lower() == str(name).strip().lower():
            return (k, *v)
    return None


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def in_goa(lat, lon) -> bool:
    return 14.85 <= float(lat) <= 15.85 and 73.62 <= float(lon) <= 74.35


# Schematic (approximate) outline of Goa for the offline map: (lat, lon), clockwise from the north-west tip.
# Hand-digitised for display only - not a survey boundary.
GOA_OUTLINE = [
    (15.80, 73.77), (15.74, 73.68), (15.68, 73.70), (15.60, 73.73), (15.54, 73.76), (15.50, 73.80), (15.45, 73.80),
    (15.40, 73.79), (15.37, 73.83), (15.28, 73.91), (15.20, 73.92), (15.09, 73.92), (15.01, 74.02), (14.90, 74.08),
    (14.90, 74.14), (14.95, 74.22), (15.02, 74.30), (15.12, 74.28), (15.22, 74.30), (15.32, 74.33), (15.43, 74.26),
    (15.52, 74.20), (15.62, 74.17), (15.72, 74.12), (15.80, 74.02), (15.80, 73.77),
]
