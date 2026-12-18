const box = {
  maxWidth: 780,
  margin: "0 auto",
  padding: "40px 24px",
  color: "#e2e8f0",
  fontFamily: "Georgia, serif",
  lineHeight: 1.65,
  fontSize: 15,
};
const h2 = { color: "#f5b301", marginTop: 32, marginBottom: 8, fontSize: 20 };
const link = { color: "#f5b301" };
const MAIL = "suport@medicarplus.es";

const Mail = () => (
  <a href={`mailto:${MAIL}`} style={link}>
    {MAIL}
  </a>
);

export default function PrivacyPage() {
  return (
    <div data-testid="privacy-page" style={{ minHeight: "100vh", background: "linear-gradient(135deg,#0f172a,#1e293b)" }}>
      <div style={box}>
        <h1 style={{ color: "#f5b301", fontSize: 32, marginBottom: 6 }}>Política de privacidad</h1>
        <p style={{ color: "#94a3b8", fontSize: 13 }}>Versión 2026-12 · Última actualización: 18/12/2026</p>

        <h2 style={h2}>1. Responsable del tratamiento</h2>
        <p>
          <b>Marc Brugulat Lopez</b> · Carrer de l'Arquebisbe Alemany 25, 08500 Vic (Barcelona)
          <br />
          Contacto: <Mail />
        </p>

        <h2 style={h2}>2. Qué datos tratamos</h2>
        <ul>
          <li>
            <b>Datos de nuestros clientes</b> (quien contrata MediCar Plus): nombre, empresa, NIF/CIF, email, teléfono,
            identificador de instalación, datos de pago (gestionados por Stripe), IP de activación y el registro de
            aceptación de los términos (fecha, hora, IP y versión aceptada).
          </li>
          <li>
            <b>Copias de seguridad en la nube</b>: con licencia activa, el programa envía a nuestros servidores una copia
            de los datos guardados en él, que puede incluir datos de los clientes de nuestro cliente (nombre, DNI, tipo de
            revisión, importes, teléfono). Estos datos los tratamos <b>como encargado del tratamiento</b> (ver punto 7).
          </li>
        </ul>

        <h2 style={h2}>3. Finalidad</h2>
        <ul>
          <li>Gestionar la prueba, la licencia, los pagos y las facturas.</li>
          <li>Prestar soporte técnico y enviar avisos del servicio (activación, renovación, actualizaciones).</li>
          <li>Guardar, restaurar y sincronizar las copias de seguridad del propio cliente.</li>
          <li>Conservar la prueba de aceptación de los términos y cumplir obligaciones legales y fiscales.</li>
        </ul>

        <h2 style={h2}>4. Base legal</h2>
        <p>
          Ejecución del contrato de licencia, el consentimiento marcado en los formularios y en el programa, y el
          cumplimiento de obligaciones legales (fiscales y contables).
        </p>

        <h2 style={h2}>5. Conservación</h2>
        <p>
          Mientras seas cliente y, después, durante los plazos legales (fiscales: hasta 6 años). El registro de
          aceptación de los términos se conserva mientras puedan existir responsabilidades. Las copias en la nube se
          devuelven o suprimen cuando lo solicites al terminar la relación, salvo obligación legal de conservarlas.
        </p>

        <h2 style={h2}>6. Destinatarios y proveedores</h2>
        <p>
          No vendemos ni cedemos datos a terceros, salvo obligación legal. Utilizamos proveedores que tratan datos por
          cuenta nuestra: alojamiento en la nube y base de datos, Stripe (pagos), Resend (emails) y, solo si activas
          esas funciones opcionales en el programa, Twilio (SMS) y Google (inteligencia artificial). Algunos pueden estar
          fuera del Espacio Económico Europeo con las garantías del RGPD (cláusulas contractuales tipo).
        </p>

        <h2 style={h2}>7. Datos de tus clientes (encargado del tratamiento)</h2>
        <p>
          Respecto a los datos de tus clientes que guardas en MediCar Plus, <b>tú eres el responsable</b> y MediCar Plus
          el encargado (art. 28 RGPD). Solo los usamos para guardar, restaurar y sincronizar tus copias; mantenemos la
          confidencialidad, aplicamos medidas de seguridad (conexión cifrada HTTPS y acceso restringido), te avisamos de
          cualquier brecha conocida y te ayudamos a atender los derechos de tus clientes. Las condiciones completas están
          en los{" "}
          <a href="/terminos-uso.html" style={link}>
            Términos de uso
          </a>
          .
        </p>

        <h2 style={h2}>8. Tus derechos</h2>
        <p>
          Acceso, rectificación, supresión, oposición, limitación y portabilidad. Escribe a <Mail /> con el asunto
          «RGPD». También puedes reclamar ante la Agencia Española de Protección de Datos:{" "}
          <a href="https://www.aepd.es" target="_blank" rel="noreferrer" style={link}>
            www.aepd.es
          </a>
          .
        </p>

        <h2 style={h2} id="cookies">9. Cookies</h2>
        <p>
          La web usa almacenamiento técnico necesario para funcionar y una herramienta de estadística de visitas
          (PostHog) para saber qué páginas se usan y mejorar la web. No usamos cookies publicitarias. Puedes bloquear o
          borrar las cookies desde la configuración de tu navegador.
        </p>

        <h2 style={h2} id="lssice">10. Aviso legal (LSSICE)</h2>
        <p>
          Titular del sitio web medicarplus.es: <b>Marc Brugulat Lopez</b> · Carrer de l'Arquebisbe Alemany 25, 08500 Vic
          (Barcelona) · <Mail />.
        </p>

        <h2 style={h2} id="terms">11. Términos de uso</h2>
        <p>
          El uso del programa se rige por los{" "}
          <a href="/terminos-uso.html" style={link} data-testid="privacy-terms-link">
            Términos de uso y protección de datos
          </a>
          .
        </p>

        <div style={{ marginTop: 40, padding: 16, background: "#0f172a", borderRadius: 8, border: "1px solid #334155", fontSize: 13, color: "#94a3b8" }}>
          Esta política se podrá actualizar. Siempre encontrarás la versión vigente en esta página.
        </div>
        <p style={{ textAlign: "center", marginTop: 32, color: "#64748b" }}>
          <a href="/" style={link} data-testid="privacy-back-link">
            ← Volver a la web
          </a>
        </p>
      </div>
    </div>
  );
}
