# CLAUDE.md — OdontoSys: Sistema de Gestión para Consultorios Odontológicos

## Visión general del proyecto

OdontoSys es un sistema web integral para la gestión de consultorios y clínicas odontológicas. Cubre el ciclo completo: desde que un paciente agenda un turno hasta la facturación, pasando por historia clínica, presupuestos, tratamientos, imagenología y reportes. El sistema está pensado para Argentina (obras sociales, nomencladores, regulaciones locales).

**Usuarios objetivo:**
- Odontólogos (1-10 profesionales por clínica)
- Personal administrativo/recepción
- Administrador/dueño de la clínica
- Pacientes (portal limitado)

**Modelo de deployment:** Self-hosted inicialmente, con arquitectura preparada para SaaS multi-tenant a futuro.

---

## Stack tecnológico

### Backend
- **Framework:** FastAPI (Python 3.12+)
- **ORM:** SQLAlchemy 2.0 con async engine (asyncpg)
- **Migraciones:** Alembic
- **Base de datos:** PostgreSQL 16+
- **Cache / Broker:** Redis
- **Task Queue:** Celery (con Redis como broker)
- **Autenticación:** JWT (access + refresh tokens) sobre OAuth2 password flow
- **Validación:** Pydantic v2 (integrado en FastAPI)
- **Storage de archivos:** MinIO (S3-compatible) para radiografías e imágenes clínicas
- **Servidor ASGI:** Uvicorn

### Frontend
- **Framework:** React 18+ con TypeScript
- **Estilos:** Tailwind CSS 3+
- **Componentes UI:** shadcn/ui
- **State management:** Zustand (store global liviano)
- **Data fetching:** TanStack Query (React Query) para cache y sincronización con el backend
- **Routing:** React Router v6
- **Formularios:** React Hook Form + Zod (validación con schemas)
- **Gráficos/reportes:** Recharts
- **Odontograma:** Canvas API o SVG custom component

### Infraestructura / DevOps
- **Containerización:** Docker + Docker Compose
- **Reverse proxy:** Caddy (HTTPS automático con Let's Encrypt)
- **CI/CD:** GitHub Actions
- **Linting:** Ruff (Python), ESLint + Prettier (TS/React)
- **Testing:** pytest + httpx (backend), Vitest + Testing Library (frontend)

---

## Arquitectura del backend

### Estructura del proyecto (monorepo)

```
odontosys/
├── docker-compose.yml
├── backend/
│   ├── alembic/                  # Migraciones de DB
│   ├── app/
│   │   ├── main.py               # Entry point FastAPI
│   │   ├── core/
│   │   │   ├── config.py         # Settings con Pydantic BaseSettings
│   │   │   ├── security.py       # JWT, hashing, dependencias de auth
│   │   │   ├── database.py       # Engine async, session factory
│   │   │   └── permissions.py    # RBAC: roles y permisos
│   │   ├── models/               # SQLAlchemy models (1 archivo por dominio)
│   │   │   ├── user.py
│   │   │   ├── patient.py
│   │   │   ├── appointment.py
│   │   │   ├── clinical_record.py
│   │   │   ├── treatment.py
│   │   │   ├── billing.py
│   │   │   ├── insurance.py
│   │   │   ├── inventory.py
│   │   │   └── imaging.py
│   │   ├── schemas/              # Pydantic schemas (request/response DTOs)
│   │   │   └── ...               # Espeja la estructura de models/
│   │   ├── api/
│   │   │   ├── deps.py           # Dependencias compartidas (get_db, get_current_user)
│   │   │   └── v1/
│   │   │       ├── router.py     # Router central que agrupa todos los endpoints
│   │   │       ├── auth.py
│   │   │       ├── patients.py
│   │   │       ├── appointments.py
│   │   │       ├── clinical.py
│   │   │       ├── treatments.py
│   │   │       ├── billing.py
│   │   │       ├── insurance.py
│   │   │       ├── inventory.py
│   │   │       ├── imaging.py
│   │   │       └── reports.py
│   │   ├── services/             # Lógica de negocio (1 archivo por dominio)
│   │   │   └── ...
│   │   ├── repositories/         # Capa de acceso a datos (queries)
│   │   │   └── ...
│   │   └── tasks/                # Celery tasks (recordatorios, reportes async)
│   │       └── ...
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/                  # Clientes API tipados (axios/fetch wrappers)
│   │   ├── components/           # Componentes UI reutilizables
│   │   ├── features/             # Feature modules (patients/, appointments/, etc.)
│   │   ├── hooks/                # Custom hooks
│   │   ├── layouts/              # Layout shells (sidebar, topbar)
│   │   ├── lib/                  # Utilidades (formatters, validators)
│   │   ├── pages/                # Route pages
│   │   ├── stores/               # Zustand stores
│   │   └── types/                # TypeScript types/interfaces compartidos
│   ├── package.json
│   └── Dockerfile
└── docs/
    └── ...
```

### Patrón arquitectónico: Repository + Service Layer

- **Repository:** Encapsula todas las queries a la DB. Un método por operación (get_by_id, list_with_filters, create, update, delete). Recibe la session de SQLAlchemy.
- **Service:** Contiene la lógica de negocio. Orquesta repositorios, valida reglas de negocio, y maneja transacciones.
- **API (Router):** Solo se encarga de recibir el request, validar con Pydantic, llamar al service, y devolver el response.

**Regla estricta:** Los routers NUNCA acceden directamente a la DB. Siempre pasan por service → repository.

---

## Módulos funcionales

### 1. Autenticación y autorización (auth)
- Login con email + password (bcrypt hashing)
- JWT: access token (30 min) + refresh token (7 días, rotativo)
- RBAC con 4 roles: `admin`, `dentist`, `receptionist`, `patient`
- Permisos granulares por endpoint vía dependencias de FastAPI
- Audit log: toda acción que modifique datos registra user_id, timestamp, action, tabla afectada, y valores previos/nuevos (tabla `audit_logs`)

### 2. Gestión de pacientes (patients)
- CRUD completo con soft delete (campo `deleted_at`)
- Campos: datos personales, DNI, fecha nacimiento, contacto (teléfono, email, WhatsApp), obra social/prepaga + nro de afiliado, grupo sanguíneo, antecedentes médicos generales, alergias, medicación actual
- Búsqueda fuzzy por nombre/apellido (usar pg_trgm) y exacta por DNI
- Historial completo de visitas vinculado
- Consentimientos informados firmados (registro de aceptación con timestamp)

### 3. Agenda y turnos (appointments)
- Agenda por profesional con slots configurables (duración variable según tipo de práctica)
- Estados del turno: `scheduled`, `confirmed`, `in_progress`, `completed`, `cancelled`, `no_show`
- Bloqueo de horarios (vacaciones, congresos, mantenimiento de equipos)
- Recordatorios automáticos (Celery task): WhatsApp/SMS/email 24h y 2h antes
- Soporte para múltiples sillones/consultorios por sede
- Vista de agenda: diaria, semanal, mensual
- Overbooking controlado configurable

### 4. Historia clínica electrónica (clinical_records)
- Evoluciones por consulta: texto libre + campos estructurados
- Odontograma interactivo:
  - Representación SVG de las 32 piezas (adulto) / 20 piezas (niño)
  - Cada pieza tiene 5 caras (oclusal, mesial, distal, vestibular, lingual/palatina) + estado general
  - Estados por cara: sano, caries, obturación, corona, ausente, implante, endodoncia, fractura, etc.
  - Historial de cambios por pieza (cada modificación queda registrada con fecha y profesional)
- Antecedentes odontológicos específicos (bruxismo, ortodoncia previa, periodontitis, etc.)
- Vinculación con imágenes radiográficas e intraorales
- Firma digital del profesional por evolución (hash del contenido + timestamp + user_id)

### 5. Planes de tratamiento y presupuestos (treatments)
- Catálogo de prácticas con código (nomenclador), descripción, precio, y duración estimada
- Armado de plan: selección de prácticas vinculadas a piezas dentales específicas
- Estados por práctica dentro del plan: `pending`, `in_progress`, `completed`, `cancelled`
- Presupuesto: generación en PDF con detalle, descuentos, y condiciones
- Múltiples planes simultáneos por paciente
- Tracking de avance (% completado)

### 6. Facturación y cobranzas (billing)
- Registro de pagos: efectivo, tarjeta (débito/crédito), transferencia, QR
- Pagos parciales y planes de pago (cuotas)
- Emisión de recibos (PDF)
- Integración futura con facturación electrónica AFIP (ARCA)
- Cuenta corriente del paciente (balance deudor)
- Caja diaria: apertura, cierre, movimientos, arqueo

### 7. Obras sociales y prepagas (insurance)
- ABM de entidades financiadoras
- Nomencladores por entidad (cada obra social puede tener códigos y valores distintos)
- Verificación de elegibilidad del paciente
- Gestión de autorizaciones previas (nro de autorización, fecha, estado)
- Cálculo automático de copago (valor práctica - cobertura)
- Generación de lotes de presentación (formato según financiador)
- Seguimiento de estado de liquidación: presentado → auditado → liquidado → cobrado

### 8. Gestión de stock e insumos (inventory)
- Catálogo de insumos con categorías (materiales, medicamentos, descartables, instrumental)
- Control de stock con alertas de mínimo y vencimiento próximo
- Registro de lotes con fecha de vencimiento y proveedor
- Movimientos: ingreso (compra), egreso (uso en práctica), ajuste, transferencia entre sedes
- Vinculación opcional de insumos consumidos por práctica realizada (costeo)

### 9. Imagenología (imaging)
- Upload de imágenes (radiografías periapicales, panorámicas, cefalométricas, fotos intraorales)
- Storage en MinIO, referencia en DB (tabla `images`: patient_id, type, s3_key, metadata JSONB)
- Visor de imágenes con zoom, brillo/contraste, medición básica
- Vinculación a historia clínica y pieza dental específica
- Soporte para integración DICOM a futuro (diseñar el modelo de datos con esto en mente)

### 10. Reportes y analítica (reports)
- Dashboard principal con KPIs: pacientes atendidos, facturación, tasa de ausentismo, deuda total
- Reportes por período: facturación por profesional, prácticas más realizadas, nuevos pacientes
- Ranking de obras sociales por volumen y deuda
- Ocupación de agenda (% de slots usados vs disponibles)
- Exportación a Excel (xlsx) y PDF
- Generación asincrónica (Celery) para reportes pesados

---

## Reglas de negocio críticas

1. **Inmutabilidad clínica:** Las evoluciones y registros en historia clínica NO se eliminan ni editan. Se pueden agregar addendums/correcciones como nuevas entradas vinculadas a la original. Esto es requisito legal.
2. **Soft delete universal:** Ningún registro se borra físicamente. Todos los modelos tienen `deleted_at: datetime | None`.
3. **Auditoría completa:** Todo INSERT, UPDATE y DELETE se loguea en `audit_logs`.
4. **Timezone:** Toda fecha/hora se almacena en UTC. La conversión a timezone local (America/Argentina/Salta) se hace en frontend.
5. **Multitenancy:** Diseñar desde el inicio con un campo `clinic_id` en todas las tablas principales para soportar múltiples clínicas a futuro (schema compartido, datos aislados por filtro).

---

## Modelo de datos (entidades principales)

```
User (id, email, hashed_password, role, full_name, clinic_id, is_active, created_at, updated_at, deleted_at)
Patient (id, clinic_id, first_name, last_name, dni, birth_date, gender, phone, email, whatsapp, blood_type, medical_history JSONB, allergies TEXT[], current_medications TEXT[], insurance_id, insurance_member_number, created_at, updated_at, deleted_at)
Appointment (id, clinic_id, patient_id, dentist_id, office_id, start_time, end_time, status, practice_type, notes, created_at, updated_at)
ClinicalRecord (id, clinic_id, patient_id, dentist_id, appointment_id, notes TEXT, structured_data JSONB, created_at)
Odontogram (id, patient_id, tooth_number, face, status, record_id, created_at)
TreatmentPlan (id, clinic_id, patient_id, dentist_id, title, status, created_at, updated_at)
TreatmentPlanItem (id, plan_id, practice_id, tooth_number, status, notes, completed_at)
Practice (id, clinic_id, code, description, default_price, default_duration_min, category)
Budget (id, plan_id, total_amount, discount_percent, valid_until, pdf_s3_key, created_at)
Payment (id, clinic_id, patient_id, amount, method, reference, notes, created_at)
Insurance (id, name, type, contact_info JSONB, is_active)
InsurancePractice (id, insurance_id, practice_id, code, covered_amount, requires_authorization)
Authorization (id, patient_id, insurance_id, practice_id, auth_number, status, requested_at, resolved_at)
InventoryItem (id, clinic_id, name, category, current_stock, min_stock, unit)
InventoryMovement (id, item_id, type, quantity, lot_number, expiry_date, supplier, notes, created_at)
Image (id, clinic_id, patient_id, record_id, tooth_number, type, s3_key, metadata JSONB, created_at)
AuditLog (id, user_id, action, table_name, record_id, old_values JSONB, new_values JSONB, created_at)
```

---

## Convenciones de código

### Python / Backend
- Formateo: Ruff (format + lint)
- Type hints obligatorios en todas las funciones
- Docstrings en funciones de services y repositories
- Async/await en toda la capa de datos
- Naming: snake_case para variables y funciones, PascalCase para clases y modelos
- Schemas Pydantic separados: `PatientCreate`, `PatientUpdate`, `PatientResponse`, `PatientListResponse`
- HTTP status codes explícitos en cada endpoint
- Manejo de errores con excepciones custom que se traducen a HTTP responses vía exception handlers

### TypeScript / Frontend
- Strict mode habilitado
- Componentes funcionales con arrow functions
- Props tipadas con interfaces (no `any`)
- Custom hooks para lógica reutilizable
- Feature-based folder structure
- TanStack Query para todo data fetching (no useEffect + fetch manual)

### API Design
- RESTful: recursos en plural (`/api/v1/patients`, `/api/v1/appointments`)
- Versionado en URL (`/api/v1/...`)
- Paginación: cursor-based para listados grandes, offset para listados simples
- Filtros via query params: `?status=scheduled&dentist_id=1&date_from=2026-03-01`
- Respuestas consistentes: `{ "data": ..., "meta": { "total", "page", "page_size" } }`

---

## Fases de desarrollo

### Fase 1 — MVP (Core)
1. Auth (login, JWT, roles)
2. CRUD Pacientes con búsqueda
3. Agenda y turnos (CRUD + vista calendario)
4. Historia clínica básica (evoluciones de texto)
5. Catálogo de prácticas

### Fase 2 — Clínico
6. Odontograma interactivo
7. Planes de tratamiento y presupuestos (con PDF)
8. Vinculación de imágenes (upload a MinIO)

### Fase 3 — Administrativo
9. Facturación y cobranzas
10. Caja diaria
11. Gestión de obras sociales + copagos

### Fase 4 — Avanzado
12. Stock e insumos
13. Reportes y dashboards
14. Recordatorios automáticos (WhatsApp/SMS)
15. Multitenancy completo

---

## Cómo trabajar en este proyecto

- Empezar siempre por backend: modelo → migración → repository → service → router → tests
- Al crear un endpoint, escribir al menos 1 test happy-path y 1 test de error/validación
- Cada módulo nuevo requiere: modelo SQLAlchemy, schema Pydantic, repository, service, router, y tests
- Usar `docker compose up` para levantar todo el entorno (postgres, redis, minio, backend, frontend)
- Las migraciones se crean con `alembic revision --autogenerate -m "descripción"` y se aplican con `alembic upgrade head`
