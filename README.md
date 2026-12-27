# CapIV-Toolkit — Curvas tipo, fracturas y sensibilidad Arps (Argentina)

Toolkit open-source en **Python + DuckDB + SciPy** para ingerir y cruzar los datasets públicos de la Secretaría de Energía de la Nación ([datos.energia.gob.ar](https://datos.energia.gob.ar/dataset/)):

* **Capítulo IV — Producción No Convencional** (`2006-01` a `2026-11`)
* **Adjunto IV — Fracturas de Pozos de Hidrocarburos** (etapas, rama horizontal, arena y agua inyectada)

> **Arg Energy Lab** — Proyecto abierto para ingenieros en petróleo, geólogos, analistas y estudiantes.  
> **Fecha de descarga de los datos:** `2026-12-26`  
> **Caso incluido:** Vaca Muerta petróleo, últimos 5 años (**2021–2025**), pozos horizontales (**rama ≥ 500 m**), ventana de 24 meses exactos **`M0–M23`**.

---

## Qué resuelve

Cruzar los CSV pesados del Capítulo IV con el Adjunto IV de fracturas, deduplicar pozos con múltiples registros, alinear por **mes de producción efectiva (`M0, M1, …, M23`)**, normalizar por **1.000 m de rama lateral** o **etapa de fractura**, calcular **curvas tipo P10 / P50 / P90** y evaluar la **sensibilidad de declinación de Arps (EUR)** en segundos.

---

## Estructura del repositorio

```text
capiv-toolkit/
├── data/                                    # CSV crudos (excluidos en .gitignore)
├── src/capiv_toolkit/
│   ├── __init__.py
│   ├── ingest.py                            # DuckDB: ingesta, limpieza, cruce por idpozo y M0–M23
│   ├── type_curves.py                       # Curvas tipo P10/P50/P90 + acumulada 180d + ranking de áreas
│   ├── arps.py                              # Arps (Exp., Hip., Hip. Modificada) + sensibilidad de EUR (SciPy)
│   └── plots.py                             # 4 gráficos oscuros 1600×900 px estilo Arg Energy Lab
├── scripts/
│   └── run_vaca_muerta_5y.py                # Pipeline reproducible completo
├── tests/
│   ├── test_arps.py                         # Tests unitarios del ajustador de Arps y sensibilidad
│   └── test_ingest_and_type_curves.py       # Tests de cruce Cap. IV + Adj. IV y percentiles (datos sintéticos)
├── output/
│   ├── 01_curvas_tipo_top_areas_1000m.png
│   ├── 02_scatter_rama_vs_acum180d.png
│   ├── 03_ranking_areas_1000m_y_etapa.png
│   ├── 04_arps_ajuste_y_eur_areas.png
│   ├── curvas_tipo_por_area.csv             # M0–M23
│   ├── pozos_180d_rama.csv
│   ├── resumen_areas_arps_eur.csv           # Sensibilidad EUR ordenada por n
│   └── reporte_tecnico.md                   # Incluye casos atípicos (164941 y <10 kbbl)
├── LICENSE
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Instalación rápida

1. **Clonar el repo y crear entorno virtual:**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```
2. **Descargar ambos CSV** desde `datos.energia.gob.ar`, ubicarlos en `data/` y **renombrarlos** exactamente así (el portal puede descargarlos con otro sufijo numérico o nombre):
   ```text
   data/produccion_de_pozos_de_gas_y_petroleo_no_convencional_213.csv
   data/datos_de_fractura_de_pozos_de_hidrocarburos_adjunto_iv_actualizacion_diaria_208.csv
   ```
   *(También podés cambiar las rutas `PROD_CSV` / `FRAC_CSV` al inicio de `scripts/run_vaca_muerta_5y.py`.)*
3. **Ejecutar tests unitarios y pipeline:**
   ```bash
   # Tests (PowerShell: $env:PYTHONPATH="src")
   PYTHONPATH=src python -m unittest discover -s tests -v

   # Análisis completo Vaca Muerta (2021–2025, ventana M0–M23)
   python scripts/run_vaca_muerta_5y.py
   ```

---

## Uso rápido en Python

```python
from pathlib import Path
import duckdb
from capiv_toolkit import IngestConfig, load_and_join_capiv, compute_type_curves, compute_well_180d

con = duckdb.connect()
meta = load_and_join_capiv(
    con,
    IngestConfig(
        prod_csv=Path("data/produccion_de_pozos_de_gas_y_petroleo_no_convencional_213.csv"),
        frac_csv=Path("data/datos_de_fractura_de_pozos_de_hidrocarburos_adjunto_iv_actualizacion_diaria_208.csv"),
    ),
)
curvas = compute_type_curves(con, min_wells=20)
acum_180d = compute_well_180d(con)
```

---

## Metodología y supuestos clave

* **Identificación de pozos:** formación `'vaca muerta'`, `tipopozo` predominante `'Petrolífero'` en meses con `prod_pet > 0` (empates descartados), rama horizontal **`≥ 500 m`** y `cantidad_fracturas > 0` en Adjunto IV.
* **Deduplicación de fracturas:** en los **5 pozos** (cohorte 2021) con 2 filas en Adjunto IV, se toman los atributos de la fila de **mayor longitud de rama** (evitando sumar re-fracturas posteriores).
* **Normalización temporal (`M0–M23` = 24 meses exactos):** **`M0`** es el primer mes calendario con `prod_pet > 0` (habitualmente parcial); los meses siguientes (`M1..M23`) se cuentan por calendario. El caudal diario divide por los **días reales de cada mes** (28, 29, 30 o 31).
* **Sin mezclar ventanas incompletas:**
  * **Curvas tipo y Arps (`M0–M23`):** solo cohortes **`2021–2024`** (**896 pozos**).
  * **Acumulada 180 días y scatter (`M0–M5`):** cohortes **`2021–2025`** (**1.268 pozos** con los 6 meses calendario observados; `8` excluidos por faltante de fila).
* **Filas faltantes:** se reportan (`54` en `54` pozos sobre `26.064` pozo-meses en `M0–M23` / `M0–M11` = `0,21%`, en `2024-09` y `2026-08` en los archivos descargados) y **no** se rellenan con `0` ni se interpolan. Los meses que sí traen fila con `prod_pet = 0` cuentan como `0`.
* **Convención petrolera en percentiles:** **`P10`** = percentil 90 (caso alto), **`P50`** = mediana, **`P90`** = percentil 10 (caso bajo).
* **Sensibilidad de Arps (SciPy):** en lugar de publicar un único ranking definitivo de EUR, se evalúan 4 escenarios hiperbólicos modificados (`D_min = 7%/año` nominal, horizonte `360` meses): **`M0–M23` vs. `M0–M11`** y **`b ≤ 1,0` vs. `b ≤ 1,5`**, más `Exponencial 24m` como **referencia**. En el ajuste `24m, b ≤ 1,0`, el parámetro **`b` llega al tope (`1,00`) en varias áreas** (Vaca Muerta global, Loma Campana, La Amarga Chica, Bajada del Palo Oeste, Lindero Atravesado y Cruz de Lorena), por lo que **el EUR estimado depende directamente de ese límite**. *Los rangos de EUR son orientativos y no constituyen certificación de reservas.*

## Casos atípicos documentados *(conservados en el dataset)*

Se mantienen **todos** los pozos que cumplen el filtro objetivo (`tipopozo` predominante `'Petrolífero'`, `rama ≥ 500 m`, `etapas > 0`, `M0–M5` completos). Se documentan dos grupos de casos atípicos:

1. **Pozo `164941` (`VIS.Nq.BPO-2801(h)`, Bajada del Palo Oeste):**
   * Tiene **1 sola fila** en Adjunto IV (sin duplicados): **`1.116,0 m`** de rama, **`24` etapas**, **`5.703,7 tn`** de arena (`5,11 tn/m`), **`35.619,2 m³`** de agua inyectada (`2024-01-26` a `2024-02-03`).
   * En Cap. IV acumula **`425,6 kbbl`** en `M0–M5` (**`381,3 kbbl / 1.000 m`** con la rama declarada). Como referencia en el mismo yacimiento, `164942` declara `3.220 m` y `56` etapas para `396,8 kbbl` (`123,2 kbbl / 1.000 m`). *No se supone la causa y el pozo se conserva en el dataset.*
   * **Sensibilidad del Gráfico 2 (rama vs. acumulada `M0–M5`) sin modificar el gráfico principal:**

| Muestra | `n` pozos | Correlación `r` | Pendiente (`kbbl / +1.000 m`) |
| :--- | ---: | ---: | ---: |
| **Con `164941` (principal)** | 1.268 | **0,388** | **+37,2** |
| Sin `164941` (sensibilidad) | 1.267 | 0,403 | +38,4 |
| Diferencia (`sin − con`) | -1 | +0,015 | +1,2 |

2. **5 pozos con menos de `10 kbbl` acumulados en `M0–M5` *(conservados)*:**

| `idpozo` | Sigla | Cohorte | Área | Emp. | Rama (`m`) | Etapas | `M0–M5` (`kbbl`) | Ceros `M0–M5` | Ceros totales |
| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `166985` | `YPF.Nq.LLL-1461(h)` | 2025 | LOMA CAMPANA | `YPF` | 4.364 | 49 | **0,12** | 5 | 10 |
| `163762` | `YPF.Nq.LCav-102(h)` | 2022 | BANDURRIA SUR | `YPF` | 3.187 | 53 | **0,76** | 5 | 9 |
| `166623` | `YPF.Nq.LLL-2022(h)` | 2025 | LOMA CAMPANA | `YPF` | 4.210 | 71 | **0,78** | 5 | 17 |
| `163298` | `SHE.Nq.SB-1041(h)` | 2022 | SIERRAS BLANCAS | `SHE` | 2.657 | 45 | **4,97** | 4 | 16 |
| `165498` | `YPF.Nq.LCav-200(h)` | 2024 | BANDURRIA SUR | `YPF` | 2.922 | 22 | **5,00** | 2 | 20 |

---

## Resultados principales (Vaca Muerta `2021–2025`)

* **1.276 pozos horizontales petrolíferos** (`896` con ventana `M0–M23` + `380` de `2025`).
* **Rama vs. acumulada `M0–M5` (`n = 1.268`):** correlación Pearson **`r = 0,388`**, pendiente **`+37,2 kbbl` por cada `+1.000 m`** adicionales de rama (sin `164941`: `r = 0,403`, `+38,4 kbbl / +1.000 m`).
* **Áreas con mayor mediana `M0–M5` (`n ≥ 20`):**
  * Por `1.000 m` de rama: **Bajada del Palo Oeste (`62,9 kbbl/1.000 m`, `n=128`)** y **Mata Mora Norte (`62,5 kbbl/1.000 m`, `n=35`)** quedan **prácticamente empatados**, seguidos por Bajada del Palo Este (`60,5`, `n=25`).
  * Por etapa de fractura: **Mata Mora Norte (`4.226 bbl/etapa`, `n=35`)**, Bajada del Palo Este (`3.772`) y Sierras Blancas (`3.753`).
* **Rangos de EUR 30 años por `1.000 m` (Arps, `M0–M23` vs. `M0–M11`, `b ≤ 1,0` vs. `b ≤ 1,5`):**
  * **Vaca Muerta global (`n=896`):** **`152–336 kbbl/1.000 m`** (`24m, b≤1`: `315`, `b=1,00`, `R²=0,993`, `42,0%` del EUR en `M0–M23`).
  * **Loma Campana (`n=181`):** **`172–436 kbbl/1.000 m`** (`24m, b≤1`: `377`).
  * **La Amarga Chica (`n=169`):** **`127–310 kbbl/1.000 m`** (`24m, b≤1`: `298`).
  * **Bajada del Palo Oeste (`n=92`):** **`332–459 kbbl/1.000 m`** (`24m, b≤1`: `356`).

Detalle completo en [`output/reporte_tecnico.md`](output/reporte_tecnico.md).

---

## Gráficos generados (`1600×900` px)

### 1. Curvas tipo P50 por cada 1.000 m de rama (5 áreas con más pozos + banda P10–P90 Vaca Muerta)
![Curvas tipo por 1.000 m](output/01_curvas_tipo_top_areas_1000m.png)

### 2. Longitud de rama vs. petróleo acumulado en los primeros 6 meses
![Scatter rama vs acumulada 180d](output/02_scatter_rama_vs_acum180d.png)

### 3. Ranking de áreas por 1.000 m de rama y por etapa de fractura (`M0–M5`)
![Ranking áreas](output/03_ranking_areas_1000m_y_etapa.png)

### 4. Ajuste de Arps (`b ≤ 1,0`, `M0–M23 → M60`) y rango de sensibilidad EUR por área
![Sensibilidad Arps y EUR](output/04_arps_ajuste_y_eur_areas.png)

---

## Licencia y fuentes

- Código abierto bajo licencia MIT ([`LICENSE`](LICENSE), **Arg Energy Lab**).
- Datos públicos provenientes de `datos.energia.gob.ar` (Secretaría de Energía de la Nación).
- Verificar siempre el último reporte oficial antes de tomar decisiones técnicas o comerciales.
