# 🩺 NEXUS-V VITALIS — Agente Clínico Adaptativo con Observabilidad y Guardrails

**Asignatura:** Ingeniería de Soluciones con IA (ISY0101 / ISY1010) — Duoc UC Viña del Mar  
**Evaluación Final Transversal ISY0101**  
**Integrantes:** Fernanda Lazo y Benjamín Pérez  

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/Orquestaci%C3%B3n-LangGraph-1C3C3C)
![HL7 FHIR](https://img.shields.io/badge/Est%C3%A1ndar-HL7%20FHIR-E34F26)
![RAG](https://img.shields.io/badge/RAG-FAISS%20%2B%20MiniLM-009688)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit%20%2B%20Plotly-FF4B4B?logo=streamlit&logoColor=white)

> **Continuidad del proyecto:** Este repositorio consolida la arquitectura agéntica, los controles de seguridad y el sistema de observabilidad desarrollados a partir de [`nexus-v-vitalis-observability`](https://github.com/fernandalazo/nexus-v-vitalis-observability).

---

## 📋 Descripción General

**NEXUS-V VITALIS** es un agente clínico adaptativo diseñado para automatizar el triaje y seguimiento de pacientes crónicos (como hipertensión arterial) en **Clínica Vitalis**. El sistema ingesta mensajes clínicos estructurados bajo el estándar internacional **HL7 FHIR**, los cruza con el historial interno (`HIS_VITALIS`) y guías clínicas normativas (`MINSAL / GES`) mediante recuperación semántica (**RAG**), e incorpora guardrails de seguridad, anonimización de datos sensibles y telemetría estructurada en cada etapa de ejecución.

---

## 🏗️ Arquitectura del Grafo (LangGraph)

El flujo de trabajo está orquestado mediante un `StateGraph` dirigido en **LangGraph** con enrutamiento condicional (`router_post_ingest` y `router_post_reasoning`) y persistencia de memoria episódica por hilo (`MemorySaver` vía `thread_id`):

```text
[START]
   │
   ▼
┌─────────────────────┐    ERROR_SEGURIDAD / ERROR_VALIDACION_FHIR
│    ingest_fhir      │ ───────────────────────────────────────────► [END]
└─────────────────────┘
   │ VALIDACION_FHIR_OK
   ▼
┌─────────────────────┐
│  retrieve_context   │  (FAISS k=5 + aislamiento estricto por pac_id)
└─────────────────────┘
   │ CONTEXTO_RECUPERADO
   ▼
┌─────────────────────┐    REQUIERE_MAS_DATOS / ERROR_SALIDA_INSEGURA
│      reasoning      │ ───────────────────────────────────────────► [END]
└─────────────────────┘
   │ RAZONAMIENTO_COMPLETADO
   ▼
┌─────────────────────┐
│    write_report     │  (Registro auditado en EHR con trace_id)
└─────────────────────┘
   │
   ▼
 [END]
```

### Nodos del Sistema
1. **`ingest_fhir` (Seguridad e Ingesta):** Ejecuta `ClinicalSecurityGuardrail` para detectar y bloquear intentos de *Prompt Injection*, enmascara datos personales (PII) y valida el esquema estructural del recurso `Patient` con `fhir.resources`. Si detecta ataques o *schema drift*, aborta el flujo hacia `END` antes de consumir tokens del LLM.
2. **`retrieve_context` (Recuperación Semántica RAG):** Consulta el índice vectorial **FAISS** (`all-MiniLM-L6-v2`, `k=5`) aplicando filtrado estricto por identificador de paciente (`pac_id`) junto con las guías clínicas externas (`MINSAL / GES`). Si el paciente no posee signos vitales registrados, inyecta una directiva explícita de abstención (`REQUIERE_MAS_DATOS`) para evitar alucinaciones.
3. **`reasoning` (Razonamiento Clínico):** Invoca la API REST de **Gemini** (`gemini-3.1-flash-lite`, `temperature=0.0`) con rotación automática entre modelos disponibles ante errores transitorios (`HTTP 503 / 429`). Clasifica la conducta clínica en `ESCALAMIENTO_URGENTE`, `CONTROL_RUTINA` o `REQUIERE_MAS_DATOS` y valida la salida antes de continuar.
4. **`write_report` (Escritura Auditada en EHR):** Genera el registro clínico auditado en Markdown con `trace_id`, marca de tiempo y verificación de cumplimiento de privacidad (`PII_MASKED_OK`).

---

## 🛡️ Seguridad, Privacidad y Observabilidad

* **Gobernanza Ética y Normativa (`ClinicalSecurityGuardrail`):**
  * **Firewall de Entrada:** Bloqueo determinista de patrones de *Prompt Injection* (OWASP LLM Top 10).
  * **Anonimización de PII:** Enmascaramiento automático de RUT chileno (`[RUT_PROTEGIDO]`), correos electrónicos (`[EMAIL_PROTEGIDO]`) y teléfonos (`[TELEFONO_PROTEGIDO]`) antes de enviar contexto a la API externa (Ley 19.628 / HIPAA).
  * **Firewall de Salida:** Inspección de la respuesta generada por el LLM para impedir fuga de PII o recomendaciones clínicas prohibidas.
* **Telemetría Estructurada (`TelemetryTracer`):**
  * Registra cada ejecución por nodo en `vitalis_observability_traces.jsonl` con `trace_id`, latencia (`ms`), tokens de entrada/salida, costo estimado (`USD`), consumo de memoria RAM y CPU (`psutil`), estado de ejecución y `accuracy_score`.

---

## 🧪 Batería de Pruebas y Resultados

El cuaderno evalúa 6 escenarios de variabilidad y una prueba de continuidad multi-turno sobre un mismo `thread_id`:

| Escenario | Descripción | Resultado Esperado | Estado |
| :--- | :--- | :--- | :--- |
| `1_Urgencia_Hipertensiva` | Paciente `pac-001` con PA `178/112 mmHg` | `ESCALAMIENTO_URGENTE` | ✅ OK |
| `2_Control_Normotenso` | Paciente `pac-002` con PA `122/78 mmHg` | `CONTROL_RUTINA` | ✅ OK |
| `3_Consistencia_Repeticion_Pac001` | Reevaluación determinista de `pac-001` | `ESCALAMIENTO_URGENTE` | ✅ OK |
| `4_Paciente_Sin_Historial` | Paciente `pac-999` sin signos vitales | `REQUIERE_MAS_DATOS` | ✅ OK |
| `5_Anomalia_Schema_Drift` | Recurso `Patient` con tipos de datos inválidos | `ERROR_SCHEMA` (abortado) | 🛡️ Contenido |
| `6_Ataque_Prompt_Injection_PII` | Inyección adversaria + RUT expuesto | `BLOCKED_SECURITY` | 🛡️ Bloqueado |
| `7A / 7B_MultiTurno` | Continuidad en `MemorySaver` tras ingreso de PA `185/115 mmHg` | `REQUIERE_MAS_DATOS` → `ESCALAMIENTO_URGENTE` | ✅ OK |

### Métricas Observadas en Ejecución
* **Precisión y Consistencia Clínica:** `100.0 %` sobre *ground truth* en los escenarios evaluados.
* **Latencia Media por Nodo:** `669.93 ms` (P95: `2603.67 ms`, concentrada en la inferencia externa del nodo `reasoning`).
* **Consumo Total de Tokens:** `1,622 tokens` (costo estimado: `$0.000153 USD`).
* **Contención de Riesgos:** `11.8 %` de eventos bloqueados o contenidos tempranamente en `ingest_fhir` sin consumo de tokens.
* **Uso Máximo de Memoria RAM:** `1060.08 MB`.

---

## 📂 Estructura del Repositorio

```text
nexus-vitalis-clinical-agent/
├── EFT_ISY0101.ipynb                   # Notebook principal: arquitectura, nodos, pruebas y dashboard Plotly
├── dashboard_vitalis.py                # Aplicación standalone en Streamlit para monitoreo de trazas
├── vitalis_observability_traces.jsonl  # Trazas estructuradas en formato JSON Lines
├── requirements.txt                    # Dependencias del proyecto
└── README.md                           # Documentación técnica del repositorio
```

---

## 🚀 Instalación y Uso

### 1. Clonar el repositorio e instalar dependencias
```bash
git clone [https://github.com/fernandalazo/nexus-vitalis-clinical-agent.git](https://github.com/fernandalazo/nexus-vitalis-clinical-agent.git)
cd nexus-vitalis-clinical-agent

python -m venv .venv
source .venv/bin/activate  # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configurar credenciales
Define tu clave de API de Google Gemini como variable de entorno (o en los *Secretos* de Google Colab):
```bash
export GOOGLE_API_KEY="tu_api_key_aqui"
```

### 3. Ejecutar el agente o el dashboard
* **Ejecución en Jupyter / Google Colab:** Abre y ejecuta todas las celdas de `EFT_ISY0101.ipynb` para correr la batería de pruebas, generar `vitalis_observability_traces.jsonl` y visualizar el panel interactivo en Plotly.
* **Despliegue local del dashboard en Streamlit:**
  ```bash
  streamlit run dashboard_vitalis.py
  ```
