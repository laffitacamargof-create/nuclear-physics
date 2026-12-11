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

## Módulos

### qcol/laffita_space.py
Define nodos con amplitud compleja, acoplamientos con pesos complejos, cadenas y polígonos; valida identificadores y referencias; calcula desplazamientos, área vectorial orientada, área y perímetro. La topología no se infiere de distancias.

### qcol/laffita_topology.py
Construye cadenas desde caminos declarados y polígonos desde ciclos del grafo de acoplamiento. Calcula componentes conexos, rango cíclico (eta_1=E-V+\beta_0) y característica de Euler. La enumeración de todos los ciclos simples puede crecer exponencialmente y por eso tiene un límite configurable.

### qcol/laffita_dynamics.py
Ofrece dos proyecciones que permanecen separadas:
- build_laffita_mode_snapshot: nodos que representan modos fermiónicos independientes.
- build_laffita_fermionic_snapshot: nodos que representan configuraciones completas de Fock.

También implementa evolución unitaria exacta para Hamiltonianos hermíticos independientes del tiempo:
\[
|\Psi(t)\rangle=e^{-iH(t-t_0)/\hbar}|\Psi(t_0)\rangle.
\]
Cada instante genera una instantánea con nodos, amplitudes, acoplamientos, cadenas/polígonos e invariantes físicos y geométricos. Esta versión no pretende resolver todavía Hamiltonianos dependientes del tiempo.

### qcol/laffita_invariants.py
Compara invariantes físicos, topológicos y geométricos entre instantáneas. Devuelve invariant, variant o insufficient_data según las tolerancias declaradas. Es un diagnóstico numérico sobre los datos suministrados, no una demostración de un teorema general.

## Convención de visualización pendiente de confirmación

El modelo guarda (A_i\) como número complejo completo. Para renderizarlo en una altura cartesiana real se usa provisionalmente (|A_i|), mientras la fase se conserva en el dato. Esta es sólo una convención de visualización. La transcripción completa de «Formalización del espacio de la Laffita 2.0» no estuvo disponible en la recuperación histórica; por tanto, la regla definitiva que esa conversación haya fijado para representar una amplitud compleja en el eje vertical debe contrastarse antes de declararla axioma.

## Secuencia de trabajo acordada

1. Completar el formalismo matemático.
2. Identificar y contrastar invariantes geométricos con invariantes cuánticos, fermiónicos y físicos; formular teoremas.
3. Formalizar y verificar los resultados en Lean.

## Estado de implementación

El núcleo de datos, la generación topológica, las instantáneas fermiónicas, la evolución unitaria de Hamiltonianos estáticos y la comparación numérica de invariantes están implementados en esta rama. La integración visual específica de Laffita dentro de la interfaz de Quantum App y la formalización/prueba de teoremas en Lean todavía no están completadas. No se han modificado los cambios de main.
