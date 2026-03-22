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

## Arquitectura multi-tenant y multi-sucursal

### Jerarquía de datos: Tenant → Branch

El sistema maneja DOS niveles de organización que no deben confundirse:

**Tenant** (inquilino) = la empresa / razón social / entidad jurídica.
- Es la unidad de aislamiento de datos: un tenant NUNCA ve datos de otro tenant.
- Es la unidad de contrato comercial y facturación de la plataforma.
- Ejemplo: "Odontología Manzur SRL" es un tenant.

**Branch** (sucursal) = la sede física dentro de un tenant.
- Es la unidad operativa: tiene su propia agenda, caja, stock y sillones.
- Comparte con las otras sucursales del mismo tenant: pacientes, profesionales, catálogo de prácticas, reportes consolidados.
- Ejemplo: "Sucursal Centro", "Sucursal Cerrillos" son branches del mismo tenant.

### Clasificación de entidades por nivel

**Entidades a nivel de TENANT** (compartidas entre sucursales):
- Tenant, User, Patient, Insurance, Practice, TreatmentPlan, TreatmentPlanItem, Budget, InsurancePractice, AuditLog
- Estas entidades llevan `tenant_id` pero NO `branch_id` (o lo llevan opcionalmente como referencia informativa).
- Un paciente se registra UNA vez y puede atenderse en cualquier sucursal.
- Un profesional pertenece al tenant y puede tener acceso a una o varias sucursales.

**Entidades a nivel de BRANCH** (específicas de cada sucursal):
- Branch, Office (sillones), Appointment, Payment, CashRegister, CashMovement, InventoryItem, InventoryMovement, Image
- Estas entidades llevan AMBOS: `tenant_id` (para aislamiento de tenant) Y `branch_id` (para separación por sede).
- La caja se abre/cierra por sucursal. El stock es por sucursal. Los turnos se agendan en una sucursal.

**Entidades mixtas** (pertenecen al tenant pero registran en qué branch ocurrieron):
- ClinicalRecord, Odontogram, Authorization
- Llevan `tenant_id` + `branch_id`. El branch indica DÓNDE se realizó, pero el dato es visible desde cualquier sucursal del tenant.
- Ejemplo: la evolución clínica de un paciente registra que se hizo en "Sucursal Centro", pero el dentista de "Sucursal Cerrillos" puede verla.

### Filtrado en dos capas

**Capa 1 — Aislamiento de tenant (obligatoria, siempre):**
- Toda query incluye `WHERE tenant_id = X`.
- Se aplica automáticamente en la capa de repository.
- El `tenant_id` se extrae del JWT del usuario autenticado.
- Es no-negociable: NINGÚN endpoint puede acceder a datos de otro tenant.

**Capa 2 — Filtro de branch (contextual):**
- Se aplica según el contexto de la operación:
  - Agenda/turnos → filtra por `branch_id` de la sucursal activa.
  - Historia clínica del paciente → NO filtra por branch (el paciente es compartido).
  - Caja diaria → filtra por `branch_id`.
  - Stock → filtra por `branch_id`.
  - Reportes → permite filtrar por branch o ver consolidado ("Todas las sucursales").
- El `branch_id` activo viene del frontend (selector de sucursal en el header).

### Acceso multi-sede

La tabla `UserBranchAccess` vincula usuarios con sucursales. Un usuario puede:
- Tener acceso a 1 sola sucursal (recepcionista de una sede).
- Tener acceso a N sucursales (dentista que trabaja en 2 sedes).
- Tener acceso a TODAS las sucursales (dueño/admin).

Además, un usuario puede tener ROLES DISTINTOS por sucursal:
- Admin en la sucursal que dirige.
- Dentista en otra sucursal donde colabora.

### JWT payload

```json
{
  "sub": "user_uuid",
  "tenant_id": "tenant_uuid",
  "active_branch_id": "branch_uuid",
  "accessible_branch_ids": ["branch_uuid_1", "branch_uuid_2"],
  "role": "admin",
  "exp": 1234567890
}
```

El `active_branch_id` determina el contexto operativo actual. El frontend envía un header `X-Branch-Id` que el backend valida contra `accessible_branch_ids`.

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
│   │   │   ├── permissions.py    # RBAC: roles y permisos
│   │   │   └── tenant.py         # Tenant context: extracción de tenant_id y branch_id
│   │   ├── models/               # SQLAlchemy models (1 archivo por dominio)
│   │   │   ├── tenant.py         # Tenant, Branch, UserBranchAccess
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
│   │   │   ├── deps.py           # Dependencias: get_db, get_current_user, get_tenant_context
│   │   │   └── v1/
│   │   │       ├── router.py     # Router central que agrupa todos los endpoints
│   │   │       ├── auth.py
│   │   │       ├── tenants.py    # CRUD tenants y branches (solo superadmin)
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
│   │   │   ├── base.py           # BaseRepository con filtro automático de tenant_id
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
│   │   │   └── BranchSelector.tsx  # Selector de sucursal activa en el header
│   │   ├── features/             # Feature modules (patients/, appointments/, etc.)
│   │   ├── hooks/
│   │   │   └── useBranch.ts      # Hook para branch activo y cambio de sucursal
│   │   ├── layouts/              # Layout shells (sidebar, topbar con branch selector)
│   │   ├── lib/                  # Utilidades (formatters, validators)
│   │   ├── pages/                # Route pages
│   │   ├── stores/
│   │   │   └── branchStore.ts    # Zustand store para branch activo
│   │   └── types/                # TypeScript types/interfaces compartidos
│   ├── package.json
│   └── Dockerfile
└── docs/
    └── ...
```

### Patrón arquitectónico: Repository + Service Layer

- **Repository:** Encapsula todas las queries a la DB. Un método por operación (get_by_id, list_with_filters, create, update, delete). Recibe la session de SQLAlchemy. El `BaseRepository` aplica automáticamente `WHERE tenant_id = X` en todas las queries.
- **Service:** Contiene la lógica de negocio. Orquesta repositorios, valida reglas de negocio, y maneja transacciones.
- **API (Router):** Solo se encarga de recibir el request, validar con Pydantic, llamar al service, y devolver el response.

**Regla estricta:** Los routers NUNCA acceden directamente a la DB. Siempre pasan por service → repository.

### BaseRepository con filtro de tenant automático

```python
class BaseRepository:
    """Todos los repositories heredan de esta clase.
    Aplica filtro de tenant_id automáticamente en TODA query."""

    def __init__(self, session: AsyncSession, tenant_id: UUID):
        self.session = session
        self.tenant_id = tenant_id

    async def _base_query(self):
        """Toda query parte de aquí — garantiza aislamiento de tenant."""
        return select(self.model).where(self.model.tenant_id == self.tenant_id)

    async def get_by_id(self, id: UUID):
        query = (await self._base_query()).where(self.model.id == id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    # ... list, create, update, delete siguen el mismo patrón
```

Para entidades a nivel de branch, el repository agrega un filtro adicional:

```python
class BranchScopedRepository(BaseRepository):
    """Para entidades que se filtran por branch además de tenant."""

    def __init__(self, session: AsyncSession, tenant_id: UUID, branch_id: UUID):
        super().__init__(session, tenant_id)
        self.branch_id = branch_id

    async def _base_query(self):
        base = await super()._base_query()
        return base.where(self.model.branch_id == self.branch_id)
```

### Dependencia de contexto de tenant

```python
# api/deps.py
async def get_tenant_context(
    current_user: User = Depends(get_current_user),
    branch_id: UUID | None = Header(None, alias="X-Branch-Id"),
) -> TenantContext:
    """Extrae y valida el contexto de tenant + branch del request."""
    tenant_id = current_user.tenant_id

    if branch_id and branch_id not in current_user.accessible_branch_ids:
        raise HTTPException(403, "No access to this branch")

    return TenantContext(
        tenant_id=tenant_id,
        branch_id=branch_id or current_user.default_branch_id,
        user=current_user,
    )
```

---

## Módulos funcionales

### 1. Autenticación y autorización (auth)
- Login con email + password (bcrypt hashing)
- JWT: access token (30 min) + refresh token (7 días, rotativo)
- RBAC con 5 roles: `superadmin`, `admin`, `dentist`, `receptionist`, `patient`
  - `superadmin`: gestión de tenants y branches (solo plataforma)
  - `admin`: configuración del tenant, gestión de usuarios y branches propios
  - `dentist`: HCE, odontograma, planes, sus turnos. No ve facturación ni caja.
  - `receptionist`: agenda, datos básicos de pacientes, cobros, caja. No modifica HCE.
  - `patient`: portal limitado (ver turnos, presupuestos, confirmar citas).
- Permisos granulares por endpoint vía dependencias de FastAPI
- `UserBranchAccess`: acceso y rol por sucursal (un usuario puede tener roles distintos en distintas sucursales)
- Audit log: toda acción que modifique datos registra user_id, tenant_id, branch_id, timestamp, action, tabla afectada, y valores previos/nuevos (tabla `audit_logs`)

### 2. Gestión de tenants y branches (tenants)
- CRUD de tenants (solo superadmin de plataforma)
- CRUD de branches por tenant (admin del tenant)
- Configuración por tenant: nombre comercial, CUIT, razón social, logo, datos fiscales
- Configuración por branch: nombre, dirección, teléfono, horarios de atención, sillones/consultorios
- Activación/desactivación de branches

### 3. Gestión de pacientes (patients) — nivel TENANT
- CRUD completo con soft delete (campo `deleted_at`)
- Campos: datos personales, DNI, fecha nacimiento, contacto (teléfono, email, WhatsApp), obra social/prepaga + nro de afiliado, grupo sanguíneo, antecedentes médicos generales, alergias, medicación actual
- Búsqueda fuzzy por nombre/apellido (usar pg_trgm) y exacta por DNI
- **El paciente pertenece al TENANT, no a una branch.** Se registra una vez y puede atenderse en cualquier sucursal.
- Historial completo de visitas vinculado (con indicación de en qué branch se atendió)
- Consentimientos informados firmados (registro de aceptación con timestamp)

### 4. Agenda y turnos (appointments) — nivel BRANCH
- Agenda por profesional con slots configurables (duración variable según tipo de práctica)
- **Los turnos se agendan en una BRANCH específica** (sucursal + sillón)
- Estados del turno: `scheduled`, `confirmed`, `in_progress`, `completed`, `cancelled`, `no_show`
- Bloqueo de horarios (vacaciones, congresos, mantenimiento de equipos)
- Recordatorios automáticos (Celery task): WhatsApp/SMS/email 24h y 2h antes
- Soporte para múltiples sillones/consultorios por branch (tabla `Office`)
- Vista de agenda: diaria, semanal, mensual
- Overbooking controlado configurable por branch

### 5. Historia clínica electrónica (clinical_records) — nivel TENANT con branch de referencia
- Evoluciones por consulta: texto libre + campos estructurados
- **La HCE pertenece al TENANT** (un paciente tiene UNA historia clínica). Cada evolución registra el `branch_id` donde ocurrió.
- Un dentista en sucursal B puede ver las evoluciones que se hicieron en sucursal A.
- Odontograma interactivo:
  - Representación SVG de las 32 piezas (adulto) / 20 piezas (niño)
  - Cada pieza tiene 5 caras (oclusal, mesial, distal, vestibular, lingual/palatina) + estado general
  - Estados por cara: sano, caries, obturación, corona, ausente, implante, endodoncia, fractura, etc.
  - Historial de cambios por pieza (cada modificación queda registrada con fecha, profesional y branch)
- Antecedentes odontológicos específicos (bruxismo, ortodoncia previa, periodontitis, etc.)
- Vinculación con imágenes radiográficas e intraorales
- Firma digital del profesional por evolución (hash del contenido + timestamp + user_id)

### 6. Planes de tratamiento y presupuestos (treatments) — nivel TENANT
- Catálogo de prácticas con código (nomenclador), descripción, precio, y duración estimada — a nivel de TENANT
- Armado de plan: selección de prácticas vinculadas a piezas dentales específicas
- Estados por práctica dentro del plan: `pending`, `in_progress`, `completed`, `cancelled`
- Presupuesto: generación en PDF con detalle, descuentos, y condiciones
- Múltiples planes simultáneos por paciente
- Tracking de avance (% completado)

### 7. Facturación y cobranzas (billing) — nivel BRANCH
- **Los pagos se registran en la BRANCH donde se cobran**
- Registro de pagos: efectivo, tarjeta (débito/crédito), transferencia, QR
- Pagos parciales y planes de pago (cuotas)
- Emisión de recibos (PDF)
- Integración futura con facturación electrónica AFIP (ARCA) — config fiscal por tenant
- Cuenta corriente del paciente (balance deudor) — consolidada a nivel tenant
- **Caja diaria: por BRANCH.** Apertura, cierre, movimientos, arqueo — cada sucursal tiene su caja independiente.

### 8. Obras sociales y prepagas (insurance) — nivel TENANT
- ABM de entidades financiadoras — a nivel tenant
- Nomencladores por entidad (cada obra social puede tener códigos y valores distintos)
- Verificación de elegibilidad del paciente
- Gestión de autorizaciones previas (nro de autorización, fecha, estado) — registra branch donde se solicitó
- Cálculo automático de copago (valor práctica - cobertura)
- Generación de lotes de presentación (formato según financiador) — puede ser por branch o consolidado
- Seguimiento de estado de liquidación: presentado → auditado → liquidado → cobrado

### 9. Gestión de stock e insumos (inventory) — nivel BRANCH
- Catálogo de insumos con categorías (materiales, medicamentos, descartables, instrumental) — definido a nivel tenant
- **El stock REAL es por BRANCH** (cada sucursal tiene su propio inventario)
- Control de stock con alertas de mínimo y vencimiento próximo — por branch
- Registro de lotes con fecha de vencimiento y proveedor
- Movimientos: ingreso (compra), egreso (uso en práctica), ajuste, transferencia entre branches
- Vinculación opcional de insumos consumidos por práctica realizada (costeo)
- Reporte consolidado de stock a nivel tenant para el admin

### 10. Imagenología (imaging) — nivel BRANCH con visibilidad tenant
- Upload de imágenes (radiografías periapicales, panorámicas, cefalométricas, fotos intraorales)
- Storage en MinIO, referencia en DB (tabla `images`: tenant_id, branch_id, patient_id, type, s3_key, metadata JSONB)
- **Las imágenes se suben en una BRANCH pero son visibles desde cualquier branch del tenant**
- Visor de imágenes con zoom, brillo/contraste, medición básica
- Vinculación a historia clínica y pieza dental específica
- Soporte para integración DICOM a futuro (diseñar el modelo de datos con esto en mente)

### 11. Reportes y analítica (reports)
- Dashboard principal con KPIs: pacientes atendidos, facturación, tasa de ausentismo, deuda total
- **Todos los reportes soportan dos modos:** por branch (una sucursal) o consolidado (todo el tenant)
- Reportes por período: facturación por profesional, prácticas más realizadas, nuevos pacientes
- Ranking de obras sociales por volumen y deuda
- Ocupación de agenda por branch (% de slots usados vs disponibles)
- Comparativo entre branches (facturación, ocupación, ausentismo)
- Exportación a Excel (xlsx) y PDF
- Generación asincrónica (Celery) para reportes pesados

---

## Reglas de negocio críticas

1. **Inmutabilidad clínica:** Las evoluciones y registros en historia clínica NO se eliminan ni editan. Se pueden agregar addendums/correcciones como nuevas entradas vinculadas a la original. Esto es requisito legal.
2. **Soft delete universal:** Ningún registro se borra físicamente. Todos los modelos tienen `deleted_at: datetime | None`.
3. **Auditoría completa:** Todo INSERT, UPDATE y DELETE se loguea en `audit_logs` con `tenant_id` y `branch_id`.
4. **Timezone:** Toda fecha/hora se almacena en UTC. La conversión a timezone local (America/Argentina/Salta) se hace en frontend.
5. **Aislamiento de tenant obligatorio:** TODA query a la DB pasa por `BaseRepository` que aplica `WHERE tenant_id = X`. Esto es no-negociable.
6. **Branch contextual:** Las entidades a nivel de branch se filtran por `branch_id` según el contexto operativo. Las entidades a nivel de tenant NO se filtran por branch (son compartidas).
7. **Paciente compartido:** Un paciente pertenece al tenant. Su historia clínica, odontograma y planes de tratamiento son visibles desde cualquier branch. Los turnos, pagos e imágenes registran en qué branch ocurrieron.

---

## Modelo de datos (entidades principales)

```
-- NIVEL PLATAFORMA
Tenant (id, name, legal_name, cuit, logo_s3_key, fiscal_config JSONB, plan, is_active, created_at, updated_at)
Branch (id, tenant_id, name, address, city, phone, email, schedule JSONB, is_active, created_at, updated_at)
Office (id, branch_id, name, is_active)  -- sillones/consultorios por sucursal

-- NIVEL TENANT (compartido entre branches)
User (id, tenant_id, email, hashed_password, full_name, is_active, default_branch_id, created_at, updated_at, deleted_at)
UserBranchAccess (id, user_id, branch_id, role, is_active)  -- acceso y rol por sucursal
Patient (id, tenant_id, first_name, last_name, dni, birth_date, gender, phone, email, whatsapp, blood_type, medical_history JSONB, allergies TEXT[], current_medications TEXT[], insurance_id, insurance_member_number, created_at, updated_at, deleted_at)
Practice (id, tenant_id, code, description, default_price, default_duration_min, category, is_active)
Insurance (id, tenant_id, name, type, contact_info JSONB, is_active)
InsurancePractice (id, insurance_id, practice_id, code, covered_amount, requires_authorization)
TreatmentPlan (id, tenant_id, patient_id, dentist_id, title, status, created_at, updated_at)
TreatmentPlanItem (id, plan_id, practice_id, tooth_number, status, notes, completed_at, completed_branch_id)
Budget (id, plan_id, total_amount, discount_percent, valid_until, pdf_s3_key, created_at)

-- NIVEL BRANCH (específico por sucursal)
Appointment (id, tenant_id, branch_id, patient_id, dentist_id, office_id, start_time, end_time, status, practice_type, notes, created_at, updated_at)
Payment (id, tenant_id, branch_id, patient_id, amount, method, reference, notes, created_at)
CashRegister (id, branch_id, opened_by, closed_by, opening_amount, closing_amount, expected_amount, opened_at, closed_at, status, notes)
CashMovement (id, cash_register_id, type, amount, concept, payment_id, created_at)
InventoryItem (id, tenant_id, branch_id, name, category, current_stock, min_stock, unit, is_active)
InventoryMovement (id, item_id, type, quantity, lot_number, expiry_date, supplier, destination_branch_id, notes, created_at)

-- NIVEL MIXTO (tenant con referencia a branch)
ClinicalRecord (id, tenant_id, branch_id, patient_id, dentist_id, appointment_id, notes TEXT, structured_data JSONB, created_at)
Odontogram (id, tenant_id, patient_id, tooth_number, face, status, record_id, branch_id, created_at)
Authorization (id, tenant_id, branch_id, patient_id, insurance_id, practice_id, auth_number, status, requested_at, resolved_at)
Image (id, tenant_id, branch_id, patient_id, record_id, tooth_number, type, s3_key, metadata JSONB, created_at)
AuditLog (id, tenant_id, branch_id, user_id, action, table_name, record_id, old_values JSONB, new_values JSONB, created_at)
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
- **Todos los repositories heredan de `BaseRepository` (tenant-scoped) o `BranchScopedRepository`**

### TypeScript / Frontend
- Strict mode habilitado
- Componentes funcionales con arrow functions
- Props tipadas con interfaces (no `any`)
- Custom hooks para lógica reutilizable
- Feature-based folder structure
- TanStack Query para todo data fetching (no useEffect + fetch manual)
- **Header `X-Branch-Id` se envía automáticamente en todo request vía interceptor de axios/fetch**
- **BranchSelector en el layout: permite cambiar sucursal activa**
- **Zustand store `branchStore` mantiene el `activeBranchId` y la lista de branches accesibles**

### API Design
- RESTful: recursos en plural (`/api/v1/patients`, `/api/v1/appointments`)
- Versionado en URL (`/api/v1/...`)
- Paginación: cursor-based para listados grandes, offset para listados simples
- Filtros via query params: `?status=scheduled&dentist_id=1&date_from=2026-03-01`
- Respuestas consistentes: `{ "data": ..., "meta": { "total", "page", "page_size" } }`
- **Tenant y branch NO van en la URL** (no `/tenants/1/branches/2/patients`). Van en el JWT y header `X-Branch-Id`.

---

## Fases de desarrollo

### Fase 1 — MVP (Core)
1. Auth (login, JWT, roles, tenant context)
2. CRUD Tenants y Branches (admin)
3. CRUD Pacientes con búsqueda (tenant-scoped)
4. Agenda y turnos (branch-scoped + vista calendario)
5. Historia clínica básica (evoluciones de texto)
6. Catálogo de prácticas

### Fase 2 — Clínico
7. Odontograma interactivo
8. Planes de tratamiento y presupuestos (con PDF)
9. Vinculación de imágenes (upload a MinIO)

### Fase 3 — Administrativo
10. Facturación y cobranzas (branch-scoped)
11. Caja diaria por branch
12. Gestión de obras sociales + copagos

### Fase 4 — Avanzado
13. Stock e insumos (branch-scoped, con transferencias entre branches)
14. Reportes y dashboards (por branch + consolidado)
15. Recordatorios automáticos (WhatsApp/SMS)
16. Comparativo entre branches

---

## Cómo trabajar en este proyecto

- Empezar siempre por backend: modelo → migración → repository → service → router → tests
- Al crear un endpoint, escribir al menos 1 test happy-path y 1 test de error/validación
- Cada módulo nuevo requiere: modelo SQLAlchemy, schema Pydantic, repository, service, router, y tests
- **Al crear un repository, decidir si hereda de `BaseRepository` (tenant-only) o `BranchScopedRepository` (tenant + branch)**
- Usar `docker compose up` para levantar todo el entorno (postgres, redis, minio, backend, frontend)
- Las migraciones se crean con `alembic revision --autogenerate -m "descripción"` y se aplican con `alembic upgrade head`
- **Todo test debe verificar aislamiento de tenant: crear datos en tenant A, loguear como tenant B, y verificar que NO se ven**
