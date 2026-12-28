import type { LegalTexts } from "@/lib/legal";

/** The English and Spanish texts say the same, section by section; a test compares their shape. */
export const es: LegalTexts = {
  terms: {
    title: "Términos del servicio",
    lede: "Qué podés esperar de Empireo y qué espera Empireo de vos.",
    sections: [
      {
        title: "Quiénes somos",
        body: ["Empireo es operado por {company}, {address}. En este texto, «nosotros» y «Empireo» son esa empresa, y «vos» es la persona u organización que usa el servicio.", "Al crear una cuenta o usar el servicio aceptás estos términos. Si lo usás para una organización, confirmás que podés aceptarlos en su nombre."],
      },
      {
        title: "Tu cuenta",
        body: [
          "Tenés que tener al menos 18 años.",
          "Tu handle es permanente: los repositorios y las firmas lo nombran. No se le da a nadie más, ni siquiera después de que cierres la cuenta.",
          "Sos responsable de lo que se haga con tus tokens de acceso y tus claves. Eliminá un token apenas creas que lo tiene otra persona. Nunca te pedimos una clave privada.",
        ],
      },
      {
        title: "Tu contenido",
        body: [
          "Lo que publicás es tuyo. Nos permitís guardarlo, copiarlo entre nuestros servidores, procesarlo y mostrarlo, solo en la medida que hace falta para prestar el servicio.",
          "Un brain público lo puede leer y copiar cualquiera, sin cuenta. Un brain privado lo pueden leer los miembros de su proyecto. Volverlo privado frena las copias nuevas, no las que ya se hicieron.",
          "Confirmás que tenés derecho a publicar lo que publicás, incluidos los datos personales que contenga.",
        ],
      },
      {
        title: "Firmas y veredictos",
        body: ["Empireo muestra si los bytes de un brain están intactos y quién lo firmó, según lo determina el protocolo a partir de las claves. Eso no afirma que el contenido sea cierto, útil o seguro, ni respalda a quien lo firmó."],
      },
      {
        title: "Qué no está permitido",
        body: [
          "No podés usar Empireo para:",
          [
            "publicar contenido ilegal, o que infrinja derechos de alguien",
            "publicar datos personales de otras personas sin una base legal",
            "distribuir malware, o atacar o sobrecargar el servicio o a otras personas",
            "eludir los controles de acceso, los límites o las mediciones",
            "hacerte pasar por una persona u organización",
          ],
          "Si creés que un brain público infringe tus derechos, escribí a {contact}. Decinos qué brain es, qué infringe y cómo contactarte.",
        ],
      },
      {
        title: "Planes y pagos",
        body: [
          "El plan Gratis no cuesta nada. Los planes pagos, sus precios y lo que incluyen están en la sección de precios de la página de inicio y en tu página de facturación.",
          "Los pagos los maneja Polar, que es quien te vende (el «merchant of record»): te cobra, aplica los impuestos y emite la factura según sus propios términos. Nosotros no recibimos el número de tu tarjeta.",
          "La suscripción se renueva sola cada mes o cada año, al precio vigente, hasta que la canceles. Podés cancelarla cuando quieras desde tu página de facturación, y conservás el plan hasta que termine el período que pagaste.",
          "Si un pago falla, el plan pago se interrumpe hasta que se resuelva, y mientras tanto rigen los límites del plan Gratis.",
          "Si cambiamos el precio de un plan que pagás, te avisamos por email al menos 30 días antes de que se te aplique.",
          "La política de reembolsos es parte de estos términos.",
        ],
      },
      {
        title: "Límites",
        body: [
          "Cada plan tiene límites. Cuando el plan Gratis está lleno, se rechazan las subidas nuevas. Un plan pago puede pasarse de su almacenamiento, al precio por GB que se muestra con él: lo contamos una vez por día y se cobra cada mes, también cuando el plan se paga por año. Un brain privado nuevo se rechaza cuando el plan no tiene lugar. No borramos lo que ya está publicado por haber llegado a un límite, y se puede seguir leyendo.",
          "Si tu plan pago termina, tu cuenta pasa al plan Gratis y a sus límites.",
        ],
      },
      {
        title: "Disponibilidad y copias",
        body: ["Trabajamos para que el servicio funcione, pero no prometemos que no tenga interrupciones, y podemos cambiar o retirar funciones. Empireo no es una copia de seguridad: guardá tu propia copia de tus brains."],
      },
      {
        title: "Suspensión y cierre",
        body: [
          "Podés cerrar tu cuenta desde su configuración. Si tenés una suscripción que se renueva, cancelala antes. El cierre es definitivo: termina lo que quede de un período pago y borra tus proyectos y brains para todos sus miembros.",
          "Podemos suspender o cerrar una cuenta que incumpla estos términos, o cuando la ley lo exija. Antes te avisamos y te damos tiempo para corregirlo, salvo que esperar cause un daño o la ley lo impida.",
          "Si dejamos de ofrecer Empireo, te damos al menos 30 días para descargar tus brains y te devolvemos la parte del período pago que no hayas podido usar.",
        ],
      },
      {
        title: "Responsabilidad",
        body: [
          "El servicio se presta tal como está, sin más garantías que las que la ley no nos permite excluir.",
          "Hasta donde la ley lo permite, no respondemos por daños indirectos ni por pérdida de ganancias o de datos, y nuestra responsabilidad total se limita a lo que pagaste por Empireo en los 12 meses anteriores al hecho.",
          "Nada de esto limita los derechos que te da la ley de defensa del consumidor, ni la responsabilidad que la ley no permite limitar.",
        ],
      },
      {
        title: "Cambios en estos términos",
        body: ["Si hacemos un cambio que te afecta, te avisamos por email al menos 30 días antes. Si no estás de acuerdo, podés cerrar tu cuenta antes de que se aplique."],
      },
      {
        title: "Ley y contacto",
        body: ["Estos términos se rigen por {law}. Si sos consumidor, conservás la protección de la ley y los tribunales del lugar donde vivís.", "Escribí a {contact} por cualquier consulta."],
      },
    ],
  },
  privacy: {
    title: "Política de privacidad",
    lede: "Qué sabe Empireo de vos, para qué, y qué nos podés pedir.",
    sections: [
      { title: "Quién es responsable", body: ["{company}, {address}, decide cómo se usan los datos personales que se describen acá. Por cualquier tema relacionado, escribí a {contact}."] },
      {
        title: "Qué guardamos",
        body: [
          [
            "Tu cuenta: el identificador que te da Clerk, tu dirección de email, tu nombre, tu foto y tu usuario de GitHub si los tenés, y tu handle.",
            "Lo que creás: proyectos, miembros, brains, propuestas y el contenido que publicás. Un brain nombra a sus autores y a quienes lo firman.",
            "Tus claves y tokens: las claves SSH públicas, los tokens de acceso como un hash del que no se puede recuperar el token, y las credenciales de otros registros, cifradas.",
            "El uso: cuántos bytes se descargaron, cuántas búsquedas se hicieron y cuánto hay guardado, por brain y fecha, y quién publicó en el registro.",
            "El nombre, los primeros caracteres y el último uso de cada token, y el usuario de cada credencial de otro registro.",
            "Tu suscripción: plan, estado y fechas.",
            "Registros técnicos de los servidores, como la dirección IP, la hora y la dirección pedida, para mantener seguro el servicio y encontrar fallas.",
          ],
          "No recibimos ni guardamos el número de tu tarjeta, y nunca pedimos una clave privada.",
        ],
      },
      {
        title: "Para qué",
        body: [
          [
            "Para darte el servicio y cobrarlo: hace falta para cumplir nuestro contrato con vos.",
            "Para mantenerlo seguro, prevenir abusos y entender cuánto se usa: es nuestro interés legítimo.",
            "Para cumplir obligaciones legales, como las contables.",
          ],
          "No vendemos tus datos, no mostramos publicidad y no usamos lo que publicás para entrenar modelos.",
        ],
      },
      {
        title: "Qué ven los demás",
        body: ["Tu handle, tu nombre y tu foto aparecen donde participás, y las propuestas sobre un brain público son públicas. Una clave que verificaste vincula sus firmas con tu handle. Un brain público lo puede ver y copiar cualquiera, con los nombres y las firmas que contiene. Un brain privado lo ven los miembros de su proyecto."],
      },
      {
        title: "Quién más los maneja",
        body: [
          [
            "Clerk: cuentas, ingreso y sesiones. Si entrás con GitHub o Google, también participan ellos.",
            "Polar: pagos, impuestos y facturas. Recibe tu dirección de email y un identificador de tu cuenta cuando empezás a suscribirte, lo que escribas en su página y, si te pasás del almacenamiento de tu plan, por cuánto cada día. Cuando se cierra una cuenta, recibe el identificador para terminar cualquier suscripción. Polar es responsable de esos datos según su propia política.",
            "{hosting}: servidores y almacenamiento.",
            "GitHub, solo si importás tus claves públicas: recibe tu usuario de GitHub.",
            "Docker Hub o el registro de GitHub, solo si vinculás un brain que vive ahí: reciben la credencial que guardaste para ellos.",
            "{runtime}: el texto de las búsquedas, cuando las responde el runtime remoto.",
          ],
          "Algunos están en otros países, entre ellos Estados Unidos. Cuando la ley lo exige, usamos las garantías que pide, como las cláusulas contractuales tipo.",
          "Entregamos datos a una autoridad solo cuando la ley nos obliga.",
        ],
      },
      { title: "Cookies", body: ["Usamos solo las cookies que el servicio necesita: las que pone Clerk para mantener tu sesión y proteger el ingreso, y una con el idioma de la página. No hay publicidad ni analítica."] },
      {
        title: "Cuánto tiempo",
        body: [
          "Guardamos tus datos mientras tu cuenta está abierta. Cuando la cerrás, tu perfil, tus proyectos, brains, claves, tokens y credenciales se borran de nuestra base de datos, salvo lo que sigue.",
          "Esto queda:",
          [
            "el handle y el identificador de Clerk, para que nadie tome tu nombre ni reabra la cuenta",
            "las cifras de uso, que ya no están vinculadas a vos",
            "los nombres de tus repositorios y el registro de lo que se publicó en ellos, que incluyen el handle",
            "las propuestas que hiciste sobre brains de otras personas, y tu nombre, claves y firmas dentro de brains ajenos",
            "los archivos guardados de tus brains, a los que nadie puede llegar por el servicio, hasta que los borre una de las limpiezas del registro, y más tarde de sus copias de seguridad",
            "las facturas, que Polar conserva el tiempo que exige la ley",
          ],
          "Las copias que otras personas ya descargaron están fuera de nuestro control.",
        ],
      },
      {
        title: "Tus derechos",
        body: [
          "Según dónde vivas, podés pedir ver tus datos, corregirlos, borrarlos, recibir una copia u oponerte a un uso. Escribí a {contact}: respondemos dentro de los 30 días. Podemos pedirte que demuestres que la cuenta es tuya.",
          "También podés reclamar ante la autoridad de protección de datos de tu país.",
        ],
      },
      { title: "Seguridad", body: ["Las conexiones van cifradas, las credenciales se guardan cifradas o como hashes, y cada acceso al registro usa un permiso que dura un minuto. Si una filtración afecta tus datos, te avisamos a vos y a las autoridades como lo exige la ley."] },
      { title: "Menores", body: ["Empireo no es para menores de 18 años, y no guardamos sus datos a sabiendas."] },
      { title: "Cambios", body: ["Si cambiamos esta política de un modo que te afecta, te avisamos por email antes de que se aplique."] },
    ],
  },
  refunds: {
    title: "Política de reembolsos",
    lede: "Cuándo te devolvemos el dinero, y cómo pedirlo.",
    sections: [
      {
        title: "Los primeros 14 días",
        body: ["Si no estás conforme con tu primer pago de un plan, pedí el reembolso dentro de los 14 días del pago y te lo devolvemos completo. No hace falta que des un motivo.", "Lo mismo vale para cada renovación anual, dentro de los 14 días del cobro."],
      },
      {
        title: "Después",
        body: ["Podés cancelar cuando quieras. La suscripción no se renueva y conservás el plan hasta que termine el período; ahí se cobra por última vez el almacenamiento por encima del plan. No devolvemos el resto de un período ya empezado, salvo en los casos que siguen."],
      },
      {
        title: "Siempre",
        body: ["También te devolvemos el dinero si:", ["se te cobró dos veces, o por error", "el servicio falló durante mucho tiempo por nuestra culpa: te devolvemos la parte del período que no pudiste usar", "dejamos de ofrecer el plan antes de que termine el período que pagaste", "la ley del lugar donde vivís te da ese derecho"]],
      },
      {
        title: "Cómo pedirlo",
        body: [
          "Escribí a {contact} desde la dirección de tu cuenta, con la fecha del cobro o el número de factura. Respondemos dentro de los 5 días hábiles.",
          "Polar, que es el vendedor, hace el reembolso al mismo medio de pago, con sus impuestos. Tu banco puede tardar varios días en mostrarlo.",
          "Cuando devolvemos un período completo, el plan termina y tu cuenta pasa a Gratis. No se borra nada, pero los límites de Gratis se aplican a lo nuevo.",
        ],
      },
      { title: "Tus derechos como consumidor", body: ["Esta política se suma a los derechos que te da la ley, incluido el de arrepentirte de una compra a distancia. No los reemplaza."] },
    ],
  },
};
