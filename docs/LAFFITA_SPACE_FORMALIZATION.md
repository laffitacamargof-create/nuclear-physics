# Espacio de Laffita — implementación independiente

Esta rama implementa la estructura geométrica y combinatoria del Espacio de Laffita como una capa matemática propia. No sustituye el espacio de Fock ni identifica sus vértices con modos individuales: admite proyecciones desde estructuras físicas, pero conserva separadas la estructura abstracta, la topología de acoplamiento y la incrustación geométrica.

## Base formal recuperada

La información disponible de las conversaciones previas fija:

- Un nodo se expresa como (R_i=(O_{1,i},O_{2,i},A_i)). (O_1) y (O_2) son observables/coordenadas físicas seleccionables; (A_i\in\mathbb C) es una amplitud compleja que conserva módulo y fase.
- El valor probabilístico asociado a una amplitud es (|A_i|^2). La normalización depende del objeto físico que se esté representando; para una expansión completa en una base ortonormal se exige (sum_i |A_i|^2=1).
- El grafo de acoplamiento es explícito. La cercanía geométrica no crea una arista. El desplazamiento geométrico (E_{ij}=R_j-R_i) no es, por sí solo, un acoplamiento.
- Una cadena es una secuencia ordenada de nodos y un polígono es un ciclo ordenado. Su frontera debe estar soportada por las aristas del grafo correspondiente.
- Se distinguen el grafo de modos y el grafo de configuraciones de Fock. Ninguno de ellos se identifica con el espacio de Fock como espacio de Hilbert.
- En la aplicación fermiónica se conservan ocupaciones (n_i\in\{0,1\}), exclusión de Pauli, antisimetría y relaciones CAR:
  \(\{a_i,a_j^\dagger\}=\delta_{ij}I\), \(\{a_i,a_j\}=0\), \(\{a_i^\dagger,a_j^\dagger\}=0\).
- Para observables no conmutativos, la pareja de valores usada como coordenadas de una incrustación no se presenta como distribución conjunta de medición.
- La conservación de área o perímetro no se presupone: se calcula y se contrasta con invariantes físicos.

## Capas implementadas

1. **Dato de nodo:** coordenadas (O_1,O_2), amplitud compleja, módulo, fase y probabilidad.
2. **Topología:** acoplamientos dirigidos/no dirigidos con pesos complejos, cadenas y ciclos.
3. **Geometría:** incrustación real 3D, vectores de desplazamiento, área vectorial orientada, área y perímetro.
4. **Validación:** referencias a nodos existentes, identificadores únicos y soporte topológico explícito de las fronteras.
5. **Interoperabilidad:** adaptador desde la red fermiónica de configuraciones de Fock, con selección explícita de los observables de los ejes.

## Convención de visualización provisional

Una amplitud compleja no puede ser una coordenada cartesiana real sin una regla de representación. El modelo conserva (A_i\) completo y, por defecto, proyecta la altura como (|A_i|), sin descartar la fase. Esta es una convención de renderizado, no una identificación de la amplitud compleja con un número real. La regla definitiva de proyección 3D debe ser confirmada contra el postulado exacto de la conversación «Formalización del espacio de la Laffita 2.0».

## Orden de desarrollo acordado

1. Completar el formalismo matemático.
2. Identificar y contrastar invariantes geométricas con invariantes cuánticas, fermiónicas y físicas; formular teoremas.
3. Formalizar y verificar los resultados en Lean.

## Estado

Este módulo es el núcleo de datos/topología/geometría. La generación algorítmica de estructuras desde grafos, la evolución temporal de configuraciones, la comparación de invariantes entre representaciones, la integración visual 3D y las pruebas formales en Lean siguen siendo etapas de implementación; no se declaran terminadas por la existencia del núcleo.
