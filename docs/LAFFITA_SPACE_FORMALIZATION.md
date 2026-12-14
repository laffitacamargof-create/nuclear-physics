# Espacio de Laffita — formalización e implementación

Esta rama contiene una implementación matemática independiente para el Espacio de Laffita. La estructura de Laffita no se identifica con el espacio de Fock: puede recibir una proyección desde una descripción fermiónica, manteniendo separadas la estructura abstracta, la topología de acoplamiento y la incrustación geométrica.

## Fundamentos recuperados de las conversaciones

La información histórica recuperada fija los siguientes elementos:

- Un nodo se representa por (R_i=(O_{1,i},O_{2,i},A_i)). (O_1) y (O_2) son observables/coordenadas físicas seleccionables; (A_i\in\mathbb C) es una amplitud compleja cuyo módulo y fase se conservan.
- La probabilidad asociada a una amplitud es (|A_i|^2). Para una expansión completa en una base ortonormal normalizada, (sum_i|A_i|^2=1).
- El grafo de acoplamiento se declara explícitamente. La cercanía geométrica no crea una arista. El desplazamiento (E_{ij}=R_j-R_i) no implica, por sí mismo, acoplamiento.
- Las cadenas son secuencias ordenadas. Los polígonos son ciclos ordenados. Cada paso de una cadena y cada lado de un polígono debe estar respaldado por una arista.
- La dirección de una arista se conserva: una cadena debe seguir el sentido de un acoplamiento dirigido. Los componentes conexos y el rango de ciclos se calculan sobre el grafo subyacente sin orientación; la enumeración de ciclos respeta las flechas.
- Se distinguen dos niveles: el grafo de modos fermiónicos y el grafo de configuraciones completas de Fock. Ninguno se confunde con el espacio de Hilbert de Fock.
- En el caso fermiónico se mantienen (n_i\in\{0,1\}), exclusión de Pauli, antisimetría y CAR:
  \(\{a_i,a_j^\dagger\}=\delta_{ij}I\), \(\{a_i,a_j\}=0\), \(\{a_i^\dagger,a_j^\dagger\}=0\).
- Si los observables elegidos no conmutan, sus valores usados como coordenadas de una incrustación no se presentan como una distribución conjunta de medición.
- La conservación de área y perímetro no se presupone. Se miden y se comparan con invariantes físicos.

## Independencia de entradas y salidas

El motor admite hiperaristas e_i=(V_i,I_i,O_i,λ_i), donde I_i y O_i son
subconjuntos independientes de V_i. No se exige que sean disjuntos: un mismo
vértice puede participar como entrada y salida. Se admiten cuatro casos:
I=∅ y O=∅ (relación bidireccional/no orientada), I≠∅ y O=∅ (solo entradas),
I=∅ y O≠∅ (solo salidas), e I≠∅ y O≠∅ (relación dirigida). Esta
clasificación no se confunde con la orientación geométrica de un dibujo ni
con la hermiticidad del Hamiltoniano. Las hiperaristas se serializan y se
representan separadamente de los acoplamientos binarios. La topología de
hipergrafo se calcula mediante su grafo bipartito de incidencia.

## Álgebra de reconfiguración

Una reconfiguración basis-preserving S₀→S₁ conserva la identidad de los
vértices y registra, nodo por nodo, ΔO₁, ΔO₂ y ΔA complejo; también registra
los cambios explícitos del conjunto de acoplamientos e hiperaristas. Se
implementan identidad, inversa y composición, con verificación de que los
espacios intermedios coinciden. Un cambio de identidad de la base no se
disfraza como desplazamiento: requiere una transformación de base explícita.
La álgebra se expone mediante POST /laffita/reconfigure.

## Módulos

### qcol/laffita_space.py
Define nodos con amplitud compleja, acoplamientos con pesos complejos, cadenas y polígonos; valida identificadores y referencias; calcula desplazamientos complejos, área vectorial orientada, perímetro y
residuo de planaridad. En ciclos no planos informa por separado la norma del
área vectorial y el área superficial de una triangulación en abanico desde el
primer vértice; la regla de triangulación queda serializada y no se confunde
con un área superficial única independiente de la triangulación. La topología
no se infiere de distancias.

### qcol/laffita_topology.py
Construye cadenas desde caminos declarados y polígonos desde ciclos del grafo de acoplamiento. Calcula componentes conexos, rango cíclico (β₁ = E − V + β₀) y característica de Euler. La enumeración de todos los ciclos simples puede crecer exponencialmente y por eso tiene un límite configurable.

### qcol/laffita_dynamics.py
Ofrece dos proyecciones que permanecen separadas:
- build_laffita_mode_snapshot: nodos que representan modos fermiónicos independientes.
- build_laffita_fermionic_snapshot: nodos que representan configuraciones completas de Fock.
Ambas tienen evolución estática y dependiente del tiempo, seleccionables en
POST /laffita/evolve mediante graph_type = "mode" o "fock".

También implementa evolución unitaria exacta para Hamiltonianos hermíticos independientes del tiempo y propagación de punto medio para Hamiltonianos dependientes del tiempo:
\[
|\Psi(t)\rangle=e^{-iH(t-t_0)/\hbar}|\Psi(t_0)\rangle.
\]
Cada instante genera una instantánea con nodos, amplitudes, acoplamientos, cadenas/polígonos, invariantes físicos, geométricos y cuánticos, además de la reconfiguración respecto al instante anterior.

### qcol/laffita_basis.py
Construye las potencias exteriores Λᴹ(U), la representación inducida en Fock
Γ(U), y transforma estados y operadores entre bases con la convención declarada.
Incluye constructores unitarios para la base de posición, la transformada de
Fourier (momento) y la base propia de un Hamiltoniano hermítico (energía).

### qcol/laffita_reconfiguration.py
Define las transiciones entre configuraciones con identidad, inversa y
composición. Registra desplazamientos exactos ΔO₁, ΔO₂ y ΔA complejo; altas y
bajas de incidencias; cambios de orientación y peso; y cambios de puertos de
hiperaristas. La orientación y los roles de puerto no se confunden con la
topología de incidencia.

### qcol/laffita_quantum_geometry.py
Calcula fidelidad, distancia y métrica de Fubini–Study, fase geométrica
discreta de Pancharatnam–Berry, matriz de correlación de un cuerpo y espectro
de ocupaciones naturales. También obtiene invariantes espectrales de
Hamiltonianos hermíticos. La evolución adjunta distancias proyectivas y
pureza de ocupaciones naturales a cada frame; estas magnitudes se distinguen
de los invariantes físicos y topológicos.

La ruta POST /laffita/apply-operators ejecuta secuencias CAR de creación,
aniquilación, transferencia y procesos compuestos; devuelve los coeficientes
complejos antes/después, la reconfiguración nodal y la comparación de
invariantes físicos y geométricos. Así se puede comprobar numéricamente si
área, perímetro, topología u observables cambian bajo cada proceso, sin
declarar su conservación como axioma.

### qcol/laffita_api.py
Expone evolución temporal, cambio de base, reconfiguración, comparación de
invariantes y topología mediante rutas HTTP bajo /laffita.

### qcol/laffita_invariants.py
Compara invariantes físicos, topológicos y geométricos entre instantáneas. Devuelve invariant, variant o insufficient_data según las tolerancias declaradas. Es un diagnóstico numérico sobre los datos suministrados, no una demostración de un teorema general.

## Amplitudes, coordenada Z y niveles de representación

Para un estado de una partícula expandido en una base ortonormal,
\(|\psi\rangle=\sum_i c_i|\phi_i\rangle\), el nodo asociado al modo
\(i\) tiene
\(R_i=(X_i,Y_i,Z_i)\), \(Z_i=|c_i|\) y \(P_i=|c_i|^2=Z_i^2\).
La fase \(\theta_i\) se conserva en el atributo complejo
\(c_i=|c_i|e^{i\theta_i}\); no se usa como coordenada vertical.

En la generalización de muchos cuerpos, el dato fundamental es el estado
global \(\rho\) (o las amplitudes completas de Fock \(C_n\) para un estado
puro). Para cada modo:
\[
N_i=\operatorname{Tr}(\rho a_i^\dagger a_i),\qquad Z_i=\sqrt{N_i}.
\]
Esta altura es una raíz de ocupación esperada, no una amplitud de Fock ni una
probabilidad. Las coherencias \(\Gamma_{ij}\) y correlaciones de orden
superior se conservan como atributos relacionales. Si no existe coherencia
que determine una fase relativa, el motor la marca como indeterminada; no
inventa una fase.

El grafo de modos es la representación nodal canónica del Espacio de Laffita.
El grafo de configuraciones completas de Fock se conserva como representación
auxiliar para estudiar amplitudes \(C_n\), transiciones y procesos CAR; sus
configuraciones no se identifican con los nodos canónicos de modo. La interfaz
mantiene fija la regla matemática de Z: \(|c_i|\) en una representación de
una partícula y \(\sqrt{N_i}\) en la representación general de muchos
cuerpos. Probabilidad y fase se muestran aparte.

## Cambios de base

La convención queda fijada para una matriz unitaria U cuyas columnas son los
vectores de la nueva base escritos en la base antigua:
c' = U†c y O' = U†OU. En el espacio fermiónico, la transformación inducida es
Γ(U)=⊕ₘ Λᴹ(U), y los coeficientes de Fock cambian como Γ(U)†|Ψ⟩. El motor
construye cada potencia exterior mediante determinantes de menores, conserva
los sectores de número de partículas y verifica la unitariedad/norma. La API
POST /laffita/change-basis devuelve el estado, los operadores y la nueva
proyección de Laffita; además contrasta la covariancia de la matriz de
correlación de un cuerpo, el espectro de ocupaciones naturales, la energía
esperada y el espectro del Hamiltoniano. El cambio de base no se confunde con una reconfiguración
que mantenga fijos los identificadores de la base.

## Dinámica

La evolución estática usa el propagador exponencial exacto para H constante.
Se añadió evolución para H(t) mediante un propagador exponencial de punto medio,
de segundo orden, con verificación de hermiticidad y conservación numérica de
la norma. La API POST /laffita/evolve acepta un Hamiltoniano constante o muestras
de H(t), genera frames y devuelve directamente la estructura esperada por el
visualizador. Para H(t), las matrices suministradas se interpolan linealmente
entre muestras; el método y sus límites quedan declarados en la respuesta.

## Secuencia de trabajo acordada

1. Completar el formalismo matemático.
2. Identificar y contrastar invariantes geométricos con invariantes cuánticos, fermiónicos y físicos; formular teoremas.
3. Formalizar y verificar los resultados en Lean.

## Integración con Quantum App

El puente de visualización expone `QuantumAppVisualBridge.requestLaffita(operation, payload)`.
Invoca el motor mediante el transporte Python existente y transfiere al
visualizador las respuestas que contienen nodos. Las operaciones permitidas
son evolución, aplicación de operadores fermiónicos, cambio de base,
reconfiguración, topología, geometría cuántica y comparación de invariantes.

## Métrica compleja candidata y fases de ciclo

El endpoint `POST /laffita/geometry` calcula la matriz de distancias euclidianas
del embedding `(O1,O2,|A|)`, matriz de Gram, centroide, tensor de covarianza,
tensor de inercia y rango afín. También informa por pares:

- `ΔA=A_j-A_i` como número complejo;
- diferencia de módulos y diferencia de probabilidades;
- fase relativa;
- probabilidades de interferencia `|A_i+A_j|²` y `|A_i-A_j|²`.

Cuando las fases relativas están determinadas por las coherencias, y se
proporcionan escalas positivas, evalúa la métrica candidata del documento.
Si alguna fase necesaria es indeterminada, el motor retira esa métrica y las
diferencias complejas/interferencias dependientes de ella en lugar de asignar
una fase arbitraria:
`d_ij=ell*sqrt((ΔO1/s1)^2+(ΔO2/s2)^2+|ΔA|^2/sA^2)`.
La respuesta la etiqueta como métrica representacional candidata, dependiente
de la convención de fase de la base, no como distancia física universal.

La métrica correlacional candidata del apartado 11.1 también está
implementada como diagnóstico opcional cuando cada nodo conserva ocupación y
coherencia de modo:
`d²_corr=ell0²[(ΔX/sX)²+(ΔY/sY)²+(Δsqrt(N)/sN)²+|Γij|²/sΓ²]`.
Se informa por separado de su disponibilidad y de las escalas usadas; no se
declara definitiva hasta comprobar positividad, separación, desigualdad
triangular y covariancia bajo cambios de base.

El análisis topológico calcula además productos complejos de acoplamientos y
fases de ciclo. Para aristas no dirigidas hermíticas usa el conjugado al recorrer
una arista en sentido opuesto a su orientación almacenada. La fase de ciclo
queda invariante bajo re-faseamientos locales consistentes; no se afirma que
permanezca invariante bajo un cambio unitario general de base.

Las interacciones fermiónicas normal ordenadas de cuerpo dos o superior pueden
declararse como `interaction_terms`. El motor las traduce a hiperaristas sobre
los modos participantes, con entradas desde los operadores de aniquilación,
salidas desde los de creación y coeficientes complejos. Si los mismos modos
aparecen en ambos conjuntos, se conservan como puertos solapados. Los términos
de un cuerpo permanecen en la capa de conexiones binarias.

## Dinámica de sistemas abiertos

El endpoint `POST /laffita/evolve-open` implementa la ecuación maestra de
Lindblad para una matriz de densidad fermiónica:
`dρ/dt=−i[H,ρ]/ℏ+Σμ γμ(LμρLμ†−{Lμ†Lμ,ρ}/2)`.
Admite Hamiltoniano constante o muestras hermíticas interpoladas linealmente,
y operadores de salto como matrices densas o como operadores CAR de creación,
aniquilación, transferencia y procesos compuestos. Las tasas deben ser
no negativas. Cada frame conserva la matriz de densidad, correlaciones,
ocupaciones, paridad, pureza, energía y, cuando se seleccionan dos observables
físicos, el grafo independiente de modos y su reconfiguración temporal.

La capa abierta no asigna amplitudes puras a una matriz mixta: la tercera
coordenada de cada modo se obtiene de \\(Z_i=\\sqrt{N_i}\\), y las
coherencias se conservan por separado. El entrelazamiento colectivo de estados
mixtos queda sin clasificar hasta que se proporcione un criterio de separabilidad
apropiado.

## Capa de muchos cuerpos y solapamientos colectivos

El mismo endpoint acepta tanto un vector puro `statevector` como una matriz
de densidad global `density_matrix`. Para una matriz mixta valida hermiticidad,
traza unidad y semidefinitud positiva, calcula correlaciones y matrices reducidas
con el orden fermiónico, y reporta pureza/entropía. No asigna automáticamente
`χ_S=1` ni crea una posición colectiva a partir de la entropía de un estado
mixto: exige un criterio de separabilidad mixto explícito. La mezcla estadística
no se confunde con entrelazamiento. El diagnóstico de entrelazamiento aplica el reordenamiento fermiónico CAR y,
por defecto, calcula la entropía accesible tras resolver los sectores de
paridad local cuando el estado global tiene paridad definida. Si el estado
mezcla sectores globales de paridad, la cantidad accesible queda indeterminada.
Para estados mixtos se aplica además un test PPT tras reordenamiento CAR con
twirl de paridad local: NPT certifica entrelazamiento; PPT certifica
separabilidad en cortes 2×2 y queda inconcluso en dimensiones mayores. Las
hiperaristas mixtas se generan solo en el caso NPT; un resultado PPT de mayor
dimensión no se etiqueta como separable.

El endpoint `POST /laffita/many-body` integra ahora la parte del formalismo que
no estaba cubierta por el primer núcleo geométrico:

- Calcula la jerarquía de correlaciones fermiónicas
  `Γ^(p)_{I;J}=⟨a†_{i1}...a†_{ip} a_{jp}...a_{j1}⟩`, respetando el orden CAR.
- Construye matrices de densidad reducidas para particiones de modos mediante
  reordenamiento fermiónico con su signo de permutación.
- Calcula pureza, entropía lineal, entropía de von Neumann y espectro reducido.
- Agrupa modos completos mediante una proyección parcial explícita
  `π: M → C`, por las claves declaradas en `partial_keys`; no identifica
  modos distintos aunque compartan configuración parcial.
- Admite conjuntos colectivos superpuestos. Para un subconjunto propio calcula
  el entrelazamiento del corte `S | Sᶜ`; para el conjunto completo calcula el
  mínimo de entropía lineal normalizada sobre biparticiones, como candidato de
  entrelazamiento genuinamente multipartito.
- Conserva la posición individual de cada modo y añade posiciones colectivas
  representacionales. La coordenada colectiva Z se construye como
  `ell_E * sqrt(eta_normalizada)`; la regla y escala quedan explícitas en la
  respuesta y no se presentan como magnitudes espaciales físicas.

La respuesta distingue explícitamente geometría, correlación, entrelazamiento,
identidad del modo y pertenencia a hiperaristas. Una hiperarista nunca se
interpreta automáticamente como certificado de entrelazamiento. El puente de
Quantum App expone la operación `many-body` y el visualizador dibuja por
separado coincidencias parciales y solapamientos colectivos.

Límite computacional: el endpoint de vector de estado admite hasta 12 modos.
Para más de 8 modos, si no se especifica `correlation_max_order`, la jerarquía
se limita por defecto al segundo orden para evitar una expansión combinatoria
incontrolada. Esto es un límite del cálculo denso actual, no una restricción
matemática del formalismo.

## Primera capa formal en Lean

El proyecto `formalization/lean` contiene una primera formalización verificable:
- `Laffita.Algebra`: amplitud compleja, no negatividad de la probabilidad,
  expansión normalizada, desplazamientos nodales y leyes de identidad,
  composición asociativa e inversa de la reconfiguración.
- `Laffita.Geometry`: altura de amplitud Z=|c|, identidad Born P=Z²,
  altura generalizada √N, no negatividad de una distancia candidata compleja
  y no negatividad de probabilidades de interferencia.
- `Laffita.Hypergraph`: conjuntos de entradas/salidas independientes,
  clasificación de los cuatro casos y demostración de que una misma entidad
  puede pertenecer simultáneamente a entradas y salidas.

La capa Lean no pretende todavía demostrar conservación de área/perímetro,
invariancia de Fubini–Study ni teoremas espectrales. Esas afirmaciones siguen
siendo objetivos de formalización; los tests numéricos no se presentan como
pruebas matemáticas generales.

## Reglas v1.0 aplicadas al contrato del motor

- El grafo canónico tiene exactamente un vértice por modo fermiónico independiente. El vector de estado completo y el retículo de configuraciones de Fock son datos/capas auxiliares, nunca una sustitución de esos vértices.
- Para una partícula, (Z_i=|c_i|). Para un estado general, (Z_i=\sqrt{N_i}=\sqrt{\langle n_i\rangle}); por tanto (Z_i^2=N_i). La coordenada es real y no negativa. Las fases relativas viven en las coherencias, no en una fase artificial del nodo.
- La convención pública del manuscrito es \(\Gamma_{ij}=\langle a_i^\dagger a_j\rangle\). El cálculo interno usa \(D_{ij}=\langle a_j^\dagger a_i\rangle=\Gamma_{ji}\); ambas se serializan con su convención explícita.
- (O_1,O_2) son observables físicos seleccionados y resueltos por modo. Si no conmutan, la pareja es una inmersión geométrica, no una distribución conjunta de medidas.
- Las aristas binarias distinguen `structural=true` de `active=true`. Una relación estructural sobrevive con coeficiente nulo; la activación se recalcula desde el Hamiltoniano en cada instante. Se conservan dirección, orientación y peso complejo.
- Las hiperaristas distinguen igualmente existencia estructural y activación. Los términos normales de interacción se conservan aunque su coeficiente sea cero; `hyperedge_samples` permite actualizar el peso por instante sin borrar la relación.
- Las hiperaristas de entrelazamiento se generan únicamente cuando una partición de estado puro declarada supera el criterio de entanglement accesible seleccionado. Por defecto se impone superselección local de paridad para estados con paridad global definida. Se etiquetan como candidatas con su partición y alcance; no se deducen de la proximidad geométrica ni de una conexión del Hamiltoniano.
- Las distancias candidatas se someten a comprobaciones numéricas de no negatividad, simetría, diagonal nula, separación y desigualdad triangular. La distancia de correlación puede fallar los axiomas y entonces se informa como no métrica; no se le asigna esa condición por definición.
- El clasificador de equivalencia evalúa por separado isomorfismo topológico (incluidas direcciones y puertos), isometría de distancias geométricas y coincidencia de firmas de invariantes físicos. La firma física es evidencia numérica limitada, no una demostración de igualdad de todas las predicciones.
- Cadenas y polígonos se aceptan como objetos ordenados explícitos y se validan contra las aristas estructurales. Los ciclos generados automáticamente son una capa adicional.
- La proyección VQE y la reconstrucción después de operadores CAR serializan los nodos canónicos como objetos Laffita completos `(O1,O2,A)`; las configuraciones de Fock permanecen en `fock_configuration_nodes` y `fock_occupation_lattice`.

## Estado de implementación

El motor operativo está implementado en esta rama: nodos con amplitudes complejas, grafos e hipergrafos, cadenas y ciclos, geometría planarity-aware, álgebra de reconfiguración, cambios de base, evolución estática y dependiente del tiempo, operadores fermiónicos, geometría cuántica, comparación de invariantes y endpoints HTTP integrados al puente de Quantum App. El visualizador usa por defecto el grafo canónico de modos, mantiene el retículo de Fock como vista auxiliar y fija Z=|cᵢ| o Z=√Nᵢ según el nivel de representación; probabilidad y fase se muestran aparte. Incluye controles para evolución unitaria y abierta, cambio de base, aplicación CAR, geometría, topología, geometría cuántica, reconfiguración y comparación de invariantes. La regresión CI del commit 7025661d445fa53af8760a6b3b358fb63893c1f8 terminó correctamente: 132 pruebas pasaron y la comprobación de sintaxis JavaScript también pasó. La biblioteca Lean también compiló correctamente en el workflow 48959901836, incluyendo las pruebas de altura de amplitud y probabilidad de Born. La formalización de los teoremas en Lean queda como fase de verificación matemática posterior; no se ha afirmado que los resultados numéricos sean teoremas. No se han modificado los cambios de main.
