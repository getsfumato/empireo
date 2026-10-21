# Prueba de escritorio de una cola de un servidor

Fuente elaborada a partir de la consigna y la resolución del TP2 de Simulación. Describe cómo completar una prueba de escritorio de eventos discretos para una cola FIFO con un único servidor.

## Significado de las siglas

- **Evento:** indica si la fila corresponde a una llegada o una salida.
- **T — Tiempo actual:** hora en la que ocurre el evento procesado.
- **NS — Número en el sistema:** cantidad de personas que permanecen dentro del sistema; incluye a quien está siendo atendido y a quienes esperan.
- **NT — Número total de personas:** cantidad acumulada de personas que ingresaron. Aumenta con las llegadas y no disminuye con las salidas.
- **TPLL — Tiempo de próxima llegada:** hora programada para el siguiente arribo.
- **TPS — Tiempo de próxima salida:** hora en la que finalizará la atención actual.
- **STLL — Sumatoria de tiempos de llegada:** acumulador de las horas de llegada procesadas.
- **STS — Sumatoria de tiempos de salida:** acumulador de las horas de salida procesadas.
- **PPS — Promedio de permanencia en el sistema:** permanencia total de las personas dividida por NT.
- **ITO — Inicio del tiempo ocioso:** hora en la que el sistema quedó vacío y comenzó un intervalo ocioso.
- **STO — Sumatoria del tiempo ocioso:** total acumulado de tiempo durante el cual el sistema estuvo vacío.
- **PTO — Porcentaje de tiempo ocioso:** porcentaje calculado a partir de STO según la fórmula indicada por el diagrama del ejercicio.
- **TF — Tiempo final:** hora límite para aceptar nuevas llegadas.
- **H.V. — Valor muy grande:** infinito práctico que indica que no existe un evento de ese tipo programado.

## Regla para elegir el próximo evento

En cada iteración se comparan TPLL y TPS. El menor de los dos se convierte en el nuevo T. Si TPLL es menor que TPS, se procesa una llegada. Si TPS es menor que TPLL, se procesa una salida. Cuando coinciden, el diagrama usa la condición TPLL menor o igual que TPS, por lo que se procesa primero la llegada y luego la salida en una segunda fila con la misma hora.

## Actualización de una llegada

Al procesar una llegada, T toma el valor de TPLL, NS aumenta en una persona, NT aumenta en una persona y STLL suma la hora T. La siguiente TPLL se obtiene sumando a T el próximo intervalo entre arribos. Si el sistema estaba vacío antes de la llegada, se inicia inmediatamente la atención y TPS se calcula como T más el tiempo de atención de esa persona. Si el servidor estaba ocupado, TPS no cambia y la persona queda esperando en la cola.

Si la llegada termina un período ocioso, se suma a STO la diferencia entre T e ITO.

## Actualización de una salida

Al procesar una salida, T toma el valor de TPS, NS disminuye en una persona y STS suma la hora T. NT no cambia. Si todavía quedan personas en el sistema, la siguiente persona de la cola comienza su atención y el nuevo TPS se calcula sumando su tiempo de atención a T. Si NS queda en cero, TPS pasa a H.V. e ITO toma la hora T porque comienza un período ocioso.

## Programación de llegadas del ejemplo

La primera llegada ocurre a las 8:00. Los intervalos entre arribos generan las siguientes horas: 8:10, 8:15, 9:15, 9:30, 10:00 y 10:35. La llegada de las 10:35 se descarta porque supera TF igual a 10:30. Las personas que ingresaron antes de TF continúan siendo atendidas aunque su salida ocurra después de esa hora.

## Secuencia de eventos del ejemplo

El sistema comienza vacío, con TPLL igual a 8:00, TPS igual a H.V., NS y NT iguales a cero e ITO igual a 8:00.

La primera persona llega a las 8:00 y recibe una atención de cuarenta minutos, por lo que su salida se programa a las 8:40. La segunda persona llega a las 8:10 y espera. La tercera llega a las 8:15 y también espera. La primera persona sale a las 8:40; la segunda es atendida durante cinco minutos y sale a las 8:45. La tercera es atendida durante quince minutos y sale a las 9:00.

El sistema permanece vacío de 9:00 a 9:15. La cuarta persona llega a las 9:15, recibe diez minutos de atención y sale a las 9:25. El sistema vuelve a quedar vacío de 9:25 a 9:30. La quinta persona llega a las 9:30, recibe treinta minutos de atención y tiene salida a las 10:00.

A las 10:00 coinciden TPLL y TPS. Se procesa primero la llegada de la sexta persona: NS pasa de una a dos personas y NT pasa a seis. Luego, en otra fila con T igual a 10:00, sale la quinta persona; NS vuelve a uno y la sexta comienza una atención de cuarenta y cinco minutos. Su salida ocurre a las 10:45. Como la llegada de las 10:35 supera TF, no se procesa. Después de la salida de las 10:45, NS es cero y tanto TPLL como TPS quedan en H.V.

## Permanencias y resultados finales

Las permanencias individuales son: cuarenta minutos para la primera persona, treinta y cinco para la segunda, cuarenta y cinco para la tercera, diez para la cuarta, treinta para la quinta y cuarenta y cinco para la sexta. La suma es doscientos cinco minutos.

STLL termina en 53:10 y STS termina en 56:35. Su diferencia es 3:25, equivalente a doscientos cinco minutos. Al dividir por las seis personas, PPS resulta igual a 0:34:10.

Los períodos ociosos son de 9:00 a 9:15 y de 9:25 a 9:30. STO resulta igual a veinte minutos. Siguiendo la convención específica del diagrama del ejercicio, PTO se calcula como STO multiplicado por cien y dividido por T expresado en minutos desde medianoche. Con T final igual a 10:45, se usan seiscientos cuarenta y cinco minutos y PTO resulta aproximadamente 3,10 por ciento.

## Construcción de la línea de tiempo

La grilla temporal se divide en intervalos de cinco minutos. Para cada persona se colorean las celdas desde su hora de llegada, inclusive, hasta su hora de salida, exclusive. Las franjas son 8:00–8:40, 8:10–8:45, 8:15–9:00, 9:15–9:25, 9:30–10:00 y 10:00–10:45. La longitud de cada franja representa la permanencia de la persona dentro del sistema.
