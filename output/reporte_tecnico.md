# Reporte técnico — CapIV-Toolkit (Vaca Muerta, cohortes 2021–2025)

**Fuentes oficiales:** Secretaría de Energía (`datos.energia.gob.ar`, Cap. IV No Convencional + Adjunto IV Fracturas)  
**Fecha de descarga:** 2026-12-26  
**Rango temporal del CSV:** `2006-01` a `2026-11`  
**Ventana de 24 meses exactos:** **`M0–M23`** (`M0` = primer mes calendario con `prod_pet > 0`).

---

## 1. Embudo de selección y control de calidad

| Paso | Pozos | Notas |
| :--- | ---: | :--- |
| Total CSV Producción No Convencional | 5,269 | 441,625 filas mensuales |
| Formación `'vaca muerta'` | 3,556 | 230,232 filas |
| Descartados: sin `prod_pet > 0` | -265 | Nunca produjeron petróleo |
| Descartados: otro `tipopozo` predominante | -622 | Mayoría no `'Petrolífero'` |
| Descartados: empate exacto con `'Petrolífero'` | -1 | Ambigüedad |
| Ventana 2021–2025: no cruzan Adjunto IV | -51 | Ausentes en Adjunto IV |
| Ventana 2021–2025: rama `< 500 m` | -6 | Verticales o ramas cortas |
| Ventana 2021–2025: sin etapas `> 0` | -0 | `cantidad_fracturas <= 0` |
| **Retenidos 2021–2025 (total)** | **1,276** | **896** con ventana `M0–M23` (`2021–2024`) + **380** de `2025` (`M0–M11`) |
| Pozos con 180d completos (`M0–M5` observados) | **1,268** | Excluidos por falta de ≥1 fila: 8 |

- **Pozos con más de 1 fila en Adjunto IV (deduplicados por mayor longitud de rama):** **5**.
- **Filas calendario faltantes en el panel `M0–M23` / `M0–M11`:** **54** (en **54** pozos de **26,064** pozo-meses = **0.21%**). No se rellenan con `0` ni se interpolan.
- **Ceros reportados (`prod_pet = 0`):** **454** filas (incluidas como `0`).
- **Meses calendario con faltantes en los archivos descargados:** `2024-09` (46), `2026-08` (8).

### Pozos retenidos con 2 filas en Adjunto IV

| `idpozo` | Cohorte | Área | Filas | Rama usada (`m`) | Etapas usadas |
| :--- | ---: | :--- | ---: | ---: | ---: |
| `161998` | 2021 | BAJADA DEL PALO OESTE | 2 | 2,708.3 | 56 |
| `161999` | 2021 | BAJADA DEL PALO OESTE | 2 | 2,611.3 | 54 |
| `162000` | 2021 | BAJADA DEL PALO OESTE | 2 | 2,708.3 | 56 |
| `162001` | 2021 | BAJADA DEL PALO OESTE | 2 | 2,756.8 | 57 |
| `162243` | 2021 | BAJO DEL CHOIQUE - LA INVERNADA | 2 | 3,063.0 | 50 |

---

## 2. Casos atípicos documentados *(conservados en el dataset)*

### A) Pozo `164941` (`VIS.Nq.BPO-2801(h)`, Bajada del Palo Oeste)

- **Filas en Adjunto IV:** **1** (sin duplicados).
  - `long_m = 1,116.0 m`, `etapas = 24`, `arena = 5,703.7 tn` (**5.11 tn/m**), `agua_iny = 35,619.2 m³`, `fecha_inicio_fractura = 2024-01-26`, `fecha_data = 2024-03-12`.
- **Producción acumulada `M0–M5` (Cap. IV):** **425.6 kbbl** (→ **381.3 kbbl / 1.000 m** con la rama declarada de `1,116 m`).
- **Referencia de comparación en el mismo yacimiento (`idpozo = 164942`):** rama `3,220 m`, `56` etapas, `M0–M5 = 396.8 kbbl` (**123.2 kbbl / 1.000 m**). La diferencia en el indicador normalizado proviene del valor de rama reportado para `164941` (`1.116 m` vs. `3.220 m` con un acumulado absoluto similar). No se supone la causa y el pozo se conserva en el dataset.

Primeros meses de `164941` en Cap. IV:

| Año-Mes | `prod_pet` (`m³`) | `prod_gas` (`km³`) | Área | Empresa |
| :--- | ---: | ---: | :--- | :--- |
| `2024-01` | 0.00 | 0.00 | BAJADA DEL PALO OESTE | `VST` |
| `2024-02` | 749.45 | 58.79 | BAJADA DEL PALO OESTE | `VST` |
| `2024-03` | 6,743.50 | 488.70 | BAJADA DEL PALO OESTE | `VST` |
| `2024-04` | 13,349.11 | 809.08 | BAJADA DEL PALO OESTE | `VST` |
| `2024-05` | 14,645.79 | 875.02 | BAJADA DEL PALO OESTE | `VST` |
| `2024-06` | 14,135.35 | 883.86 | BAJADA DEL PALO OESTE | `VST` |
| `2024-07` | 18,034.33 | 1,091.09 | BAJADA DEL PALO OESTE | `VST` |
| `2024-08` | 14,528.63 | 913.24 | BAJADA DEL PALO OESTE | `VST` |

### B) Pozos con menos de `10 kbbl` acumulados en `M0–M5` *(conservados)*

| `idpozo` | Sigla | Cohorte | Área | Emp. | Rama (`m`) | Etapas | `M0–M5` (`kbbl`) | Ceros en `M0–M5` | Ceros totales |
| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `166985` | `YPF.Nq.LLL-1461(h)` | 2025 | LOMA CAMPANA | `YPF` | 4,364 | 49 | **0.12** | 5 | 10 |
| `163762` | `YPF.Nq.LCav-102(h)` | 2022 | BANDURRIA SUR | `YPF` | 3,187 | 53 | **0.76** | 5 | 9 |
| `166623` | `YPF.Nq.LLL-2022(h)` | 2025 | LOMA CAMPANA | `YPF` | 4,210 | 71 | **0.78** | 5 | 17 |
| `163298` | `SHE.Nq.SB-1041(h)` | 2022 | SIERRAS BLANCAS | `SHE` | 2,657 | 45 | **4.97** | 4 | 16 |
| `165498` | `YPF.Nq.LCav-200(h)` | 2024 | BANDURRIA SUR | `YPF` | 2,922 | 22 | **5.00** | 2 | 20 |

*(Todos los pozos anteriores se conservan en los cálculos.)*

---

## 3. Ranking de áreas — primeros 6 meses (`M0–M5`, `2021–2025`, `n ≥ 20`)

| Área | `n` (180d) | `n` (24m) | Med. rama (`m`) | Med. etapas | `m`/etapa | Med. 180d (`kbbl`) | Med. `kbbl / 1.000 m` | Med. `bbl / etapa` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BAJADA DEL PALO OESTE | 128 | 92 | 2,828 | 50 | 57.9 | 179.7 | **62.87** | **3,571** |
| MATA MORA NORTE | 35 | 28 | 2,623 | 37 | 69.3 | 152.3 | **62.53** | **4,226** |
| BAJADA DEL PALO ESTE | 25 | 16 | 2,842 | 49 | 58.0 | 163.9 | **60.51** | **3,772** |
| SIERRAS BLANCAS | 22 | 19 | 3,030 | 45 | 59.3 | 145.4 | **59.25** | **3,753** |
| LOMA CAMPANA | 223 | 181 | 2,803 | 45 | 62.3 | 158.0 | **57.16** | **3,443** |
| RINCON DE ARANDA | 23 | 1 | 2,505 | 46 | 54.3 | 145.3 | **55.30** | **3,096** |
| LA AMARGA CHICA | 228 | 169 | 2,600 | 40 | 63.3 | 133.4 | **53.14** | **3,450** |
| COIRON AMARGO SUR OESTE | 32 | 28 | 2,912 | 45 | 59.1 | 132.4 | **50.79** | **3,245** |
| BANDURRIA SUR | 169 | 123 | 2,759 | 44 | 61.6 | 134.7 | **50.00** | **3,114** |
| CRUZ DE LORENA | 45 | 41 | 2,625 | 36 | 75.0 | 131.2 | **49.06** | **3,624** |
| COIRON AMARGO SUR ESTE | 21 | 17 | 3,031 | 48 | 62.2 | 140.5 | **48.23** | **3,022** |
| LA ANGOSTURA SUR I | 47 | 10 | 3,541 | 57 | 60.9 | 169.5 | **45.31** | **2,884** |
| LINDERO ATRAVESADO | 52 | 43 | 3,012 | 50 | 61.6 | 117.0 | **40.30** | **2,778** |
| AGUADA DEL CHAÑAR | 60 | 30 | 2,839 | 47 | 60.5 | 112.2 | **35.75** | **2,277** |
| EL TRAPIAL ESTE | 31 | 19 | 2,979 | 46 | 64.8 | 95.5 | **34.96** | **2,264** |

*Relación longitud de rama vs. acumulada `M0–M5` (`n = 1,268` pozos):* correlación Pearson **`r = 0.39`**, pendiente lineal **`+37.2 kbbl`** por cada **`+1.000 m`** de rama.

#### Sensibilidad del Gráfico 2 (con y sin `idpozo = 164941`, sin modificar el gráfico principal)

| Muestra | `n` pozos | Correlación `r` | Pendiente (`kbbl / +1.000 m`) |
| :--- | ---: | ---: | ---: |
| **Con `164941` (principal)** | 1,268 | **0.388** | **+37.2** |
| Sin `164941` (sensibilidad) | 1,267 | 0.403 | +38.4 |
| Diferencia (`sin − con`) | -1 | +0.015 | +1.2 |

---

## 4. Sensibilidad de EUR (Arps) — `M0–M23` vs. `M0–M11` y `b ≤ 1,0` vs. `b ≤ 1,5`

*Modelos evaluados sobre la curva P50 por `1.000 m` de rama (`D_min = 7%/año` nominal, horizonte `360` meses). Tabla ordenada por **`n` (cantidad de pozos)**, no por EUR, porque el resultado cambia fuertemente según `b` y la ventana de ajuste.*

| Área | `n` (`M0–M23`) | Acum. `M0–M23` (`kbbl/km`) | `b` (`24m, b≤1`) | `R²` (`24m, b≤1`) | `EUR 24m b≤1` | `EUR 12m b≤1` | `EUR 24m b≤1,5` | `EUR 12m b≤1,5` | `Exp 24m` | Rango Hip. (`kbbl/km`) | `% EUR` en `M0–M23` (`24m, b≤1`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: |
| VACA MUERTA (TODAS) | 896 | 132.1 | 1.00 | 0.993 | **314.8** | 152.1 | 335.8 | 152.1 | 157.7 | **152–336** | 42.0% |
| LOMA CAMPANA | 181 | 151.4 | 1.00 | 0.989 | **377.1** | 172.0 | 436.0 | 172.0 | 187.5 | **172–436** | 40.1% |
| LA AMARGA CHICA | 169 | 129.6 | 1.00 | 0.988 | **297.9** | 127.0 | 310.0 | 127.0 | 148.9 | **127–310** | 43.5% |
| BANDURRIA SUR | 123 | 140.0 | 0.98 | 0.965 | **340.1** | 131.1 | 340.1 | 131.1 | 168.2 | **131–340** | 41.2% |
| BAJADA DEL PALO OESTE | 92 | 159.9 | 1.00 | 0.988 | **356.1** | 332.4 | 459.0 | 433.4 | 183.1 | **332–459** | 44.9% |
| LINDERO ATRAVESADO | 43 | 89.6 | 1.00 | 0.985 | **207.8** | 109.1 | 224.4 | 109.1 | 102.9 | **109–224** | 43.1% |
| CRUZ DE LORENA | 41 | 138.3 | 1.00 | 0.966 | **350.5** | 212.5 | 449.6 | 212.5 | 178.3 | **212–450** | 39.4% |
| COIRON AMARGO SUR OESTE | 31 | 103.5 | 0.71 | 0.987 | **162.2** | 109.2 | 162.2 | 109.2 | 106.5 | **109–162** | 63.8% |
| AGUADA DEL CHAÑAR | 30 | 116.5 | 0.97 | 0.956 | **235.8** | 97.9 | 235.8 | 97.9 | 121.8 | **98–236** | 49.4% |
| MATA MORA NORTE | 28 | 117.2 | 0.95 | 0.977 | **243.0** | 158.1 | 243.0 | 158.1 | 126.9 | **158–243** | 48.2% |
| SIERRAS BLANCAS | 24 | 116.5 | 0.52 | 0.976 | **170.3** | 114.0 | 170.3 | 114.0 | 126.8 | **114–170** | 68.4% |

*Convención petrolera en curvas tipo:* `P10` = percentil 90 (caso alto), `P50` = mediana, `P90` = percentil 10 (caso bajo).  
*Aviso:* Los rangos de EUR son ejercicios paramétricos orientativos y **no** constituyen certificación de reservas ni un ranking definitivo.
