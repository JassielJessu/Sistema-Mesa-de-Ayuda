# Fuentes de los diagramas

| Archivo PNG | Fuente | Cómo regenerarlo |
|-------------|--------|------------------|
| 01_casos_de_uso.png | 01_casos_de_uso.py | `python 01_casos_de_uso.py` (requiere matplotlib) |
| 02_maquina_estados.png | 02_maquina_estados.dot | `dot -Tpng -Gdpi=200 02_maquina_estados.dot -o ../02_maquina_estados.png` |
| 03_diagrama_clases.png | generar_clases_der.py → 03_diagrama_clases.dot | `python generar_clases_der.py` y luego `dot -Tpng -Gdpi=170 03_diagrama_clases.dot -o ../03_diagrama_clases.png` |
| 04_DER.png | generar_clases_der.py → 04_DER.dot | `dot -Tpng -Gdpi=170 04_DER.dot -o ../04_DER.png` |
| 05_arquitectura.png | 05_arquitectura.dot | `dot -Tpng -Gdpi=200 05_arquitectura.dot -o ../05_arquitectura.png` |

`dot` es parte de Graphviz (https://graphviz.org). Si cambia una tabla en
`BASE_DATOS.sql`, actualice el diccionario `TABLAS` de `generar_clases_der.py`
y regenere clases y DER para que sigan coincidiendo con el SQL.
