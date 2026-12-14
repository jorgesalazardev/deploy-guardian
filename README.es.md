[English](README.md) | **Español**

# Deploy Guardian

Deploy Guardian revisa una plantilla de CloudFormation (por ejemplo, la salida de `cdk synth`) con **reglas fijas**, estima el costo mensual fijo de lo que quedaría encendido y escribe un comentario en el pull request. **Amazon Nova Lite** explica los hallazgos en lenguaje sencillo; nunca decide la severidad ni el costo.

**Demo:** https://dkt7wqggbe0cy.cloudfront.net

## Propósito

Los estudiantes y desarrolladores junior de Latinoamérica suelen aprender AWS con una cuenta gratuita o de bajo presupuesto. Una sola plantilla puede causar dos tipos de problemas:

- **Facturas sorpresa.** Algunos recursos cobran cada hora que existen, aunque nadie los use. Un NAT Gateway, por ejemplo, cuesta unos USD 33 al mes.
- **Cambios riesgosos.** Un bucket que queda público, un puerto abierto a todo internet, una política de IAM con `"*"`, o una base de datos que un despliegue reemplaza y borra.

Estos errores son fáciles de cometer y difíciles de notar en una plantilla larga. Deploy Guardian los reporta antes del despliegue, en el pull request, en inglés o español.

## Reglas

| Regla | Detecta | Severidad |
|---|---|---|
| GD-001 | S3 expuesto: Block Public Access desactivado, ACL pública, política del bucket abierta a todos | crítica |
| GD-002 | Puerto abierto a internet (0.0.0.0/0, ::/0): puertos sensibles crítico, otros puertos alto, 80/443 permitidos | crítica / alta |
| GD-003 | IAM con comodines: `Action "*"` sobre `Resource "*"` (crítica); `Action "*"` o `iam:*`/`sts:*`/`organizations:*` sobre `*` (alta) | crítica / alta |
| GD-004 | Recursos que cobran mientras están encendidos (NAT Gateway, balanceadores de carga, RDS, OpenSearch, EC2, Fargate, endpoints de interfaz, ElastiCache), según `cost_table.json`: más de USD 30 alta, USD 10-30 media, menos baja | alta / media / baja |
| GD-005 | Eliminación o reemplazo de recursos con estado, a partir de un documento `describe-change-set` | crítica / alta / media |

Los valores que no son literales (`Ref`, `Fn::GetAtt`, ...) no se evalúan: se cuentan como "no verificables" en lugar de producir falsos positivos. El umbral mensual (USD 20 por defecto) solo agrega una línea de advertencia al informe; no cambia las severidades.

El veredicto es `block` si hay algún hallazgo crítico, `warn` si hay uno alto o medio, y `ok` en los demás casos. Las reglas deciden el veredicto; la IA solo explica. El modelo recibe únicamente los hallazgos estructurados, nunca la plantilla.

## Arquitectura

```mermaid
flowchart LR
    User["Navegador"] --> CF["CloudFront"]
    CF --> S3["S3 (demo web)"]
    CF -->|"/v1/*"| API["API Gateway HTTP API"]
    PR["Pull request de GitHub"] --> GHA["GitHub Actions"]
    GHA -->|"OIDC"| Role["Rol IAM guardian-ci"]
    Role -->|"lambda:InvokeFunction"| L["Lambda guardian-analyze"]
    API --> L
    L --> DDB["DynamoDB (cuota diaria de IA)"]
    L --> SSM["SSM /guardian/ai-enabled"]
    L --> BR["Amazon Bedrock (Nova Lite)"]
```

La Lambda analiza la plantilla, aplica las reglas, pide a Nova Lite una explicación cuando la IA está habilitada y hay cuota disponible, y devuelve el informe con el comentario en Markdown. La demo web y la GitHub Action usan el mismo contrato. Los detalles están en el [documento de diseño](.sdd/specs/SPEC-001-deploy-guardian/design.md).

## Estructura

```
src/guardian/   modelos, parsers, reglas (GD-001..005), analizador, render, explicación, cuota, handler
infra/          stack de CDK (TypeScript)
web/            página estática de la demo (HTML/CSS/JS sin framework, inglés y español)
scripts/        local_server.py, guardian_pr.py y yaml_to_json.js (GitHub Action)
tests/          pruebas unitarias, golden y de contrato con pytest
.github/        workflows ci.yml y deploy-guardian.yml, dependabot.yml
.sdd/specs/     especificación: requisitos, diseño, tareas
```

## Stack

| Componente | Tecnología |
|---|---|
| Núcleo de análisis y Lambda | Python 3.13 (arm64), solo biblioteca estándar |
| Explicación | Amazon Bedrock, Amazon Nova Lite |
| API | Amazon API Gateway (HTTP API) |
| Cuota diaria de IA | Amazon DynamoDB |
| Interruptor de la IA | AWS Systems Manager Parameter Store |
| Demo web | Amazon S3 (privado) y Amazon CloudFront |
| Alerta de costo | AWS Budgets (opcional) |
| Autenticación de CI | AWS IAM y GitHub OIDC |
| Infraestructura como código | AWS CDK (TypeScript) |
| CI/CD | GitHub Actions, ruff, Trivy, gitleaks |
| Pruebas | pytest, pytest-cov |

| Servicio de AWS | Papel en el sistema |
|---|---|
| AWS Lambda | Ejecuta las reglas, la estimación de costo y el comentario. No hay nada en ejecución mientras nadie analiza una plantilla. |
| Amazon API Gateway (HTTP API) | Entrada pública de la API de la demo, con un límite de tráfico (2 solicitudes/s, ráfaga de 5). |
| Amazon Bedrock (Amazon Nova Lite) | Escribe la explicación en lenguaje sencillo, con un límite de tokens de salida. |
| Amazon DynamoDB | Cuenta las explicaciones de la IA por día. |
| AWS Systems Manager Parameter Store | Guarda el interruptor `/guardian/ai-enabled`, que apaga la explicación de la IA sin volver a desplegar. |
| Amazon S3 y Amazon CloudFront | Alojan la demo web. El bucket es privado y solo CloudFront lo lee; CloudFront también reenvía `/v1/*` a la API. |
| AWS Budgets | Presupuesto mensual con alertas por correo, que se crea solo cuando se pasa `-c budgetEmail=...`. |
| AWS IAM y GitHub OIDC | El rol `guardian-ci` da a GitHub Actions credenciales temporales y solo puede invocar `guardian-analyze`. |
| Amazon CloudWatch Logs | Guarda los logs de la Lambda (solo metadatos), durante una semana. |

## Requisitos previos

- Python 3.11 o superior (desarrollado en 3.13), para las pruebas y el servidor local. El extra `dev` instala pytest, pytest-cov y ruff.
- Node.js y npm, para la aplicación de CDK.
- Credenciales de AWS configuradas en la AWS CLI, y `cdk bootstrap` una vez por cuenta y región, solo para desplegar.
- Para la GitHub Action: un stack desplegado y la variable de repositorio `GUARDIAN_ROLE_ARN`.

## Instalación

```bash
git clone https://github.com/jorgesalazardev/deploy-guardian.git
cd deploy-guardian
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
cd infra && npm install && cd ..
```

## Configuración

### Opciones de contexto de CDK

Se pasan con `-c nombre=valor`. Los valores por defecto están en `infra/cdk.json`.

| Opción | Valor por defecto | Para qué sirve |
|---|---|---|
| `region` | `us-east-2` | Región de despliegue |
| `githubRepo` | `jorgesalazardev/deploy-guardian` | Repositorio en el que confía el rol `guardian-ci` (`owner/repo`) |
| `githubOidcSubjectPrefix` | `repo:jorgesalazardev@15270720/deploy-guardian@1495678028` | Prefijo inmutable del subject OIDC que GitHub emite para el repositorio; se acepta además de `repo:<owner>/<repo>` |
| `createOidcProvider` | `true` | Usar `false` si la cuenta tiene el proveedor OIDC de GitHub |
| `budgetEmail` | (ninguno) | Correo para las alertas del presupuesto; el presupuesto se crea solo cuando se define |
| `budgetUsd` | `10` | Monto mensual del presupuesto en USD |
| `dailyAiCap` | `150` | Máximo de explicaciones de IA por día |
| `reservedConcurrency` | (ninguno) | Concurrencia reservada de la Lambda; no se define por defecto |
| `domainName` | (ninguno) | Dominio propio de la demo web, por ejemplo `deployguardian.nextipro.com`; se define junto con `certificateArn` |
| `certificateArn` | (ninguno) | ARN de un certificado de ACM emitido en `us-east-1` para `domainName`; se define junto con `domainName`. Cuando se definen ambos, el stack también muestra `CustomDomainUrl` |

La concurrencia reservada no se define por defecto porque las cuentas nuevas de AWS tienen una cuota de concurrencia de Lambda de 10, y Lambda exige dejar 10 ejecuciones sin reservar. El límite de tráfico de la API (2 solicitudes/s, ráfaga de 5) es el tope de costo de la demo pública.

### Variables de entorno de la Lambda

El stack de CDK las define. El servidor local usa los mismos nombres.

| Variable | Para qué sirve |
|---|---|
| `GUARDIAN_AI_MODE` | `bedrock` activa Nova Lite; cualquier otro valor apaga la IA |
| `QUOTA_TABLE` | Tabla de DynamoDB para la cuota diaria |
| `AI_ENABLED_PARAM` | Parámetro de SSM del interruptor de la IA |
| `AI_ENABLED` | Interruptor de la IA cuando no se define un parámetro de SSM |
| `MODEL_ID` | ID del modelo de Bedrock (por defecto `amazon.nova-lite-v1:0`) |
| `BEDROCK_REGION` | Región de Bedrock (por defecto `us-east-2`) |
| `DAILY_AI_CAP` | Máximo de explicaciones de IA por día |
| `GUARDIAN_REPO_URL` | Enlace que se muestra en el pie del comentario |

### Variables de repositorio de GitHub

Se configuran en **Settings → Secrets and variables → Actions → Variables**.

| Variable | Valor por defecto | Para qué sirve |
|---|---|---|
| `GUARDIAN_ROLE_ARN` | (obligatoria) | Rol que se asume con OIDC: `arn:aws:iam::<account-id>:role/guardian-ci` (salida `CiRoleArn` del stack) |
| `GUARDIAN_TEMPLATE_GLOB` | (ninguno) | Plantillas adicionales, patrones separados por comas, JSON o YAML, por ejemplo `templates/**/*.yaml` |
| `GUARDIAN_CHANGESET` | (ninguno) | Ruta a un archivo JSON de `describe-change-set`; activa GD-005 |
| `GUARDIAN_LANG` | `en` | Idioma del comentario, `en` o `es` |
| `GUARDIAN_FAIL_ON_BLOCK` | `true` | Usar `false` para que el check siga en verde cuando el veredicto es `block` |

`GUARDIAN_ROLE_ARN` es una variable, no un secreto. Si falta, el job falla con un mensaje que indica que hay que configurarla.

### Demo web

`web/config.js` define `API_BASE`, la URL base de la API. Un valor vacío usa el mismo origen, lo que funciona con el servidor local y con CloudFront, que reenvía `/v1/*` a la API.

La página está disponible en inglés y en español. El selector de idioma del encabezado guarda la elección en `localStorage`, y `?lang=es` elige español. El idioma elegido se envía a la API como `options.lang`, así que los hallazgos, el comentario y la explicación de la IA también salen en ese idioma.

## Ejecución

### Servidor local (no hace falta una cuenta de AWS)

```bash
python scripts/local_server.py --port 8080
# abrir http://127.0.0.1:8080
```

El servidor local sirve `web/` y envía `POST /v1/analyze` al mismo handler de la Lambda, con la IA apagada. Para activar Amazon Bedrock, define `GUARDIAN_AI_MODE=bedrock`; esto necesita `boto3` y credenciales de AWS.

### Desplegar en AWS

```bash
cd infra
npx cdk synth                                   # no necesita credenciales
npx cdk diff  -c budgetEmail=you@example.com    # revisar antes de desplegar
npx cdk deploy -c budgetEmail=you@example.com   # necesita `cdk bootstrap` una vez por cuenta/región
npx cdk destroy                                 # eliminar todos los recursos
```

El stack `DeployGuardian` se despliega en `us-east-2` por defecto y lleva la etiqueta `project=hackathon-aws`. Sus salidas son `SiteUrl`, `ApiUrl`, `FunctionName` y `CiRoleArn`.

## Pruebas

```bash
python -m pytest
ruff check . && ruff format --check .
```

La suite cubre cada regla, los parsers, el veredicto, el comentario generado (archivos golden), el explicador, la cuota, el contrato del handler y el script de la GitHub Action.

## CI/CD

Dos workflows corren en los pull requests. `ci.yml` también corre en los pushes a `main`. Las actions de terceros están fijadas por SHA de commit, y `.github/dependabot.yml` actualiza cada semana las dependencias de pip, npm (`infra/`) y GitHub Actions.

`.github/workflows/ci.yml` tiene estos jobs. Sus nombres son los status checks requeridos.

| Job | Qué ejecuta |
|---|---|
| `validate` | `ruff check` y `ruff format --check` para Python, y `tsc --noEmit` para la aplicación de CDK |
| `test` | `pytest` con cobertura; sube `coverage.xml` como artefacto |
| `infra` | `npm ci` y `cdk synth` en `infra/`, sin credenciales de AWS |
| `security` | gitleaks sobre todo el historial y luego un escaneo del sistema de archivos con Trivy (vulnerabilidades, secretos y malas configuraciones) que reporta los hallazgos HIGH y CRITICAL y falla con CRITICAL; sube `trivy-fs.json` |
| `sbom` | SBOM CycloneDX generado con Trivy y subido como artefacto |

Trivy omite `web/samples/` y `tests/fixtures/`, que contienen plantillas riesgosas a propósito.

`.github/workflows/deploy-guardian.yml` tiene un job, **Analyze CloudFormation**. Se ejecuta en los pull requests (`opened`, `synchronize`, `reopened`). Cuando el pull request cambia `infra/`, un `cdk.json`, un archivo `*.template.*` o `*.cfn.*`, o un archivo que coincide con `GUARDIAN_TEMPLATE_GLOB`, hace lo siguiente:
  1. ejecuta `cdk synth` en `infra/` si existe `infra/cdk.json`, y reúne los archivos `infra/cdk.out/**/*.template.json`;
  2. agrega los archivos que coinciden con `GUARDIAN_TEMPLATE_GLOB`;
  3. asume el rol `guardian-ci` con GitHub OIDC y llama directamente a `guardian-analyze` con `aws lambda invoke` (`source.tool` es `github-action`);
  4. crea o actualiza un solo comentario en el pull request, que encuentra por el marcador oculto `<!-- deploy-guardian:v1 -->`;
  5. hace fallar el job si el veredicto es `block`, salvo que `GUARDIAN_FAIL_ON_BLOCK` sea `false`.

El despliegue es manual con `cdk deploy`.

### Forks y la confianza de OIDC

El rol solo confía en el subject `repo:<owner>/<repo>:pull_request` con la audiencia `sts.amazonaws.com`. Los pull requests desde forks no reciben un token OIDC y reciben un `GITHUB_TOKEN` de solo lectura, así que el workflow los omite con un mensaje. No se usa `pull_request_target`. La Lambda se invoca directamente, así que el token de GitHub no se envía a AWS.

Para usar el workflow en otro repositorio, despliega el stack con `-c githubRepo=<owner>/<repo>`, de modo que la política de confianza coincida con ese repositorio.

## API

La API de la demo desplegada expone `POST /v1/demo/analyze` y `GET /v1/health`. El handler de la Lambda también acepta `POST /v1/analyze` (lo usa el servidor local) y una invocación directa con el mismo cuerpo JSON (la usa la GitHub Action).

```json
{
  "schema_version": "1",
  "inputs": { "template": { "Resources": {} }, "changeset": { "Changes": [] } },
  "options": { "lang": "en", "explain": true, "monthly_threshold_usd": 20 }
}
```

- Se requiere `inputs.template` y/o `inputs.changeset`; `options.lang` es `en` (por defecto) o `es`.
- La respuesta tiene `verdict` (`block` | `warn` | `ok`), `summary`, `findings`, `explanation` y `comment_markdown` (el comentario del pull request, que empieza con `<!-- deploy-guardian:v1 -->`).
- Errores: `{"error": {"code", "message", "request_id"}}` con 400, 404, 413, 422 o 500.

## Documentación

- [Requisitos](.sdd/specs/SPEC-001-deploy-guardian/requirements.md)
- [Diseño](.sdd/specs/SPEC-001-deploy-guardian/design.md)
- [Tareas](.sdd/specs/SPEC-001-deploy-guardian/tasks.md)
- [README in English](README.md)

## Seguridad

- **Sin claves de AWS en GitHub.** GitHub Actions se autentica ante AWS con OIDC y credenciales temporales.
- **Mínimo privilegio.** El rol `guardian-ci` solo puede invocar `guardian-analyze`. El rol de la Lambda solo puede llamar a Bedrock para Nova Lite, actualizar la tabla de cuota, leer el parámetro del interruptor de la IA y escribir sus logs.
- **Entrada no confiable.** La plantilla nunca se envía al modelo ni se escribe en los logs. Los logs contienen solo metadatos.
- **Límites de costo.** La API pública está limitada a 2 solicitudes/s con ráfaga de 5, el cuerpo de la solicitud de la demo a 100 KB, las explicaciones de IA a una cuota diaria y la salida del modelo a 500 tokens.
- **Interruptor de la IA.** Poner el parámetro de SSM `/guardian/ai-enabled` en `false` apaga la explicación de la IA sin volver a desplegar; el informe de las reglas se devuelve igual.
- **Escaneo de secretos y dependencias.** gitleaks y Trivy se ejecutan en CI, y `.gitignore` excluye `cdk.out/`, `.env*` y `*.pem`.
- **Sitio privado.** El bucket web es privado y solo se lee a través de CloudFront.

La demo es una herramienta educativa. No reemplaza una revisión de seguridad, y no se deben pegar plantillas con datos sensibles en la demo pública.

## Contribución

1. Crea una rama y haz el cambio.
2. Ejecuta `python -m pytest`, `ruff check .` y `ruff format --check .` y, si cambias la infraestructura, `cd infra && npx tsc --noEmit && npx cdk synth`.
3. Abre un pull request. Corren los jobs de `ci.yml` y, si hay cambios de CloudFormation o CDK, también el análisis.

Mantén los identificadores del código y los logs en inglés. No subas credenciales, IDs de cuenta ni correos electrónicos.

## Licencia

[MIT](LICENSE)
