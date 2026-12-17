# Vizualizace sítě blocker.onnx

`sit-vizualizace.html` je jedna samostatná stránka: stáhněte ji a otevřete v prohlížeči
(funguje bez internetu i bez robota).

- **Cesta snímku sítí:** všech 16 kroků od vstupu po rozhodnutí, u každého vysvětlení
  a odezva vybraného snímku.
- **Jak padlo rozhodnutí:** pravděpodobnosti a prahy, přesný rozklad skóre na políčka
  mřížky a mapy zakrytí.
- **Parametry a výpočet** po blocích a **výsledky** na označených sadách.

Stránka obsahuje 10 snímků z kamery robota ze sady `field`.

## Nové vygenerování

Snímky nejsou v gitu (`data/` je v `.gitignore`), skript proto potřebuje složku s nahranými
snímky. Na PC jsou potřeba `opencv-python`, `numpy` a `onnx`.

```
python tools/vizualizace/build.py [složka se snímky, výchozí data/]
```

Skript projde všechny označené snímky stejně jako robot (`jetbot_web/netdetector.py`),
vybere ukázkové snímky a zapíše `sit-vizualizace.html` vedle sebe.
