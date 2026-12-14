[English](README.md) | **Español**

# Deploy Guardian

Detecta la infraestructura riesgosa antes de que llegue la factura. Deploy Guardian revisa una plantilla de CloudFormation (por ejemplo, la salida de `cdk synth`) con **reglas fijas**, estima el costo mensual fijo de lo que quedaría encendido y escribe un comentario en el pull request. **Amazon Nova Lite** solo explica los hallazgos en lenguaje sencillo; nunca decide la severidad ni el costo.

> **Estado:** MVP publicado en AWS. La demo web está en https://dkt7wqggbe0cy.cloudfront.net, la API corre en AWS Lambda detrás de Amazon API Gateway y Amazon Nova Lite escribe las explicaciones. La GitHub Action con OIDC está incluida en este repositorio. Hecho para el hackathon de AWS (Código Facilito, diciembre de 2026).

**Demo en vivo:** https://dkt7wqggbe0cy.cloudfront.net

## El problema

Los estudiantes y desarrolladores junior de Latinoamérica suelen aprender AWS con una cuenta gratuita o de bajo presupuesto. Aun así, una sola plantilla puede causar dos tipos de problemas:

- **Facturas sorpresa.** Algunos recursos cobran cada hora que existen, aunque nadie los use. Un NAT Gateway, por ejemplo, cuesta unos USD 33 al mes.
- **Cambios riesgosos.** Un bucket que queda público, un puerto abierto a todo internet, una política de IAM con `"*"`, o una base de datos que un despliegue reemplaza y borra.

Estos errores son fáciles de cometer y difíciles de notar en una plantilla larga. Deploy Guardian los señala **antes** del despliegue, en el pull request, en lenguaje sencillo y en inglés o español.

## Cómo funciona

1. La plantilla (JSON, como la que genera `cdk synth`) se convierte en una lista de recursos.
2. Cinco reglas fijas (GD-001 a GD-005) producen los hallazgos, su severidad y la estimación de costo.
3. El veredicto se calcula a partir de los hallazgos: `block` si hay algún hallazgo crítico, `warn` si hay uno alto o medio, y `ok` en los demás casos.
4. Amazon Nova Lite explica los hallazgos en lenguaje sencillo. Si la IA está apagada, sin cuota o falla, el informe de las reglas se devuelve igual.
5. El resultado se muestra en la página web o se publica como un único comentario en el pull request.

**Las reglas deciden; la IA solo explica.** El modelo recibe únicamente los hallazgos estructurados, nunca la plantilla, y no puede cambiar una severidad, un veredicto ni un costo.

## Servicios de AWS utilizados

| Servicio | Por qué se usa |
|---|---|
| AWS Lambda | Ejecuta las reglas, la estimación de costo y el comentario. Es serverless: no hay nada encendido ni se cobra nada mientras nadie analiza una plantilla. |
| Amazon API Gateway (HTTP API) | Es la entrada pública de la API de la demo. Limita el tráfico (2 solicitudes/s, ráfaga de 5), lo que pone un tope al costo. |
| Amazon Bedrock (Amazon Nova Lite) | Escribe la explicación de los hallazgos en lenguaje sencillo, con un límite de tokens de salida. |
| Amazon DynamoDB | Cuenta las explicaciones de la IA por día, para que el costo de la IA tenga un tope diario. |
| AWS Systems Manager Parameter Store | Guarda el interruptor `/guardian/ai-enabled`, que apaga la explicación de la IA sin volver a desplegar. |
| Amazon S3 + Amazon CloudFront | Alojan la demo web estática. El bucket es privado y solo CloudFront puede leerlo; CloudFront también reenvía `/v1/*` a la API. |
| AWS Budgets | Presupuesto mensual opcional con alertas por correo. Solo se crea cuando se pasa `-c budgetEmail=...`. |
| AWS IAM + GitHub OIDC | El rol `guardian-ci` permite que GitHub Actions llame a la Lambda con credenciales temporales. No se guardan claves de acceso de AWS en GitHub, y el rol solo puede invocar `guardian-analyze`. |
| AWS CDK (TypeScript) | Define todo lo anterior como código en `infra/`. |
| Amazon CloudWatch Logs | Guarda los logs de la Lambda (solo metadatos, nunca la plantilla), durante una semana. |

## Qué revisa

| Regla | Detecta | Severidad |
|---|---|---|
| GD-001 | S3 expuesto: Block Public Access desactivado, ACL pública, política del bucket abierta a todos | crítica |
| GD-002 | Puerto abierto a internet (0.0.0.0/0, ::/0): puertos sensibles crítico, otros puertos alto, 80/443 permitidos | crítica / alta |
| GD-003 | IAM con comodines: `Action "*"` sobre `Resource "*"` (crítica); `Action "*"` o `iam:*`/`sts:*`/`organizations:*` sobre `*` (alta) | crítica / alta |
| GD-004 | Recursos que cobran mientras están encendidos (NAT Gateway, balanceadores de carga, RDS, OpenSearch, EC2, Fargate, endpoints de interfaz, ElastiCache), según `cost_table.json`: más de USD 30 alta, USD 10-30 media, menos baja | alta / media / baja |
| GD-005 | Eliminación o reemplazo de recursos con estado, a partir de un documento `describe-change-set` | crítica / alta / media |

Los valores que no son literales (`Ref`, `Fn::GetAtt`, ...) nunca se evalúan: se cuentan como "no verificables" en lugar de producir falsos positivos. El umbral mensual (USD 20 por defecto) solo agrega una línea de advertencia al informe; no cambia las severidades.

## Ejecutar las pruebas

Python 3.11 o superior (desarrollado en 3.13). El núcleo no tiene dependencias externas; `boto3` solo hace falta para los adaptadores opcionales de AWS.

```bash
python -m venv .venv && . .venv/bin/activate
pip install pytest
python -m pytest
```

## Probarlo en local (no hace falta una cuenta de AWS)

```bash
python scripts/local_server.py --port 8080
# abrir http://127.0.0.1:8080
```

El servidor local sirve `web/` y envía `POST /v1/analyze` al mismo handler de la Lambda, con la IA apagada. Para activar Amazon Bedrock en el servidor local, define `GUARDIAN_AI_MODE=bedrock` (necesita `boto3` y credenciales de AWS).

## Desplegar en AWS (CDK, TypeScript)

```bash
cd infra && npm install
npx cdk synth                                   # no necesita credenciales
npx cdk diff  -c budgetEmail=you@example.com    # revisar antes de desplegar
npx cdk deploy -c budgetEmail=you@example.com   # necesita `cdk bootstrap` una vez por cuenta/región
npx cdk destroy                                 # eliminar todo
```

Un solo stack (`DeployGuardian`, región `us-east-2` por defecto, con la etiqueta `project=hackathon-aws`): la Lambda `guardian-analyze` (Python 3.13, arm64), una tabla de DynamoDB para la cuota diaria de la IA, el interruptor `/guardian/ai-enabled` en SSM, una HTTP API con límite de tráfico (2 solicitudes/s, ráfaga de 5), la demo web en un bucket S3 privado detrás de CloudFront (que también reenvía `/v1/*` a la API, así la página no necesita CORS), un Budget mensual opcional y el rol `guardian-ci` de GitHub OIDC, que solo puede invocar la Lambda. Opciones de contexto: `region`, `githubRepo`, `createOidcProvider=false` si la cuenta ya tiene el proveedor OIDC de GitHub, `budgetUsd`, `dailyAiCap`.

**La concurrencia reservada es opcional.** Las cuentas nuevas de AWS tienen una cuota de concurrencia de Lambda de 10, y Lambda exige dejar 10 ejecuciones sin reservar, así que allí se rechaza una reserva. El stack define `reservedConcurrentExecutions` solo cuando se pasa `-c reservedConcurrency=N`. El límite de tráfico de la API (2 solicitudes/s, ráfaga de 5) es el tope de costo de la demo pública.

## GitHub Action (comentario en el pull request)

`.github/workflows/deploy-guardian.yml` se ejecuta en los pull requests (`opened`, `synchronize`, `reopened`). Cuando el PR cambia `infra/`, un `cdk.json` o un archivo `*.template.*` / `*.cfn.*`, hace lo siguiente:

1. ejecuta `cdk synth` en `infra/` si existe `infra/cdk.json`, y reúne los archivos `infra/cdk.out/**/*.template.json`;
2. agrega los archivos que coinciden con la variable de repositorio `GUARDIAN_TEMPLATE_GLOB` (patrones separados por comas, JSON o YAML);
3. asume el rol `guardian-ci` con GitHub OIDC (sin claves de AWS) y llama directamente a `guardian-analyze` con `aws lambda invoke` (`source.tool` es `github-action`);
4. crea o actualiza **un solo** comentario en el PR, que encuentra por el marcador oculto `<!-- deploy-guardian:v1 -->`;
5. hace fallar el job si el veredicto es `block`.

Un job de `gitleaks` revisa el historial del repositorio en busca de secretos, en los pull requests y en los pushes a `main`.

### Configuración

1. Despliega el stack (crea el proveedor OIDC y el rol `guardian-ci`).
2. En GitHub: **Settings → Secrets and variables → Actions → Variables → New repository variable**. Nombre: `GUARDIAN_ROLE_ARN`. Valor: la salida `CiRoleArn` del stack, `arn:aws:iam::<ACCOUNT_ID>:role/guardian-ci`. Es una variable, no un secreto, y no se guardan claves de acceso de AWS en GitHub.
3. Abre un pull request que cambie una plantilla o `infra/`.

Si falta `GUARDIAN_ROLE_ARN`, el job falla con un mensaje que indica que hay que configurarla.

### Variables de repositorio opcionales

| Variable | Valor por defecto | Para qué sirve |
|---|---|---|
| `GUARDIAN_ROLE_ARN` | (obligatoria) | Rol que se asume con OIDC |
| `GUARDIAN_TEMPLATE_GLOB` | (ninguno) | Plantillas adicionales, por ejemplo `templates/**/*.yaml` |
| `GUARDIAN_CHANGESET` | (ninguno) | Ruta a un archivo JSON de `describe-change-set`; activa GD-005 |
| `GUARDIAN_LANG` | `en` | Idioma del comentario, `en` o `es` |
| `GUARDIAN_FAIL_ON_BLOCK` | `true` | Pon `false` para que el check siga en verde cuando el veredicto es `block` |

### Forks y la confianza de OIDC

El rol solo confía en el subject `repo:<owner>/<repo>:pull_request` con la audiencia `sts.amazonaws.com`. Los pull requests desde forks no reciben un token OIDC (y reciben un `GITHUB_TOKEN` de solo lectura), así que el workflow los omite con un mensaje. No se usa `pull_request_target`. La Lambda se invoca directamente, así que el token de GitHub nunca llega a AWS.

Para reutilizar el workflow en otro repositorio, despliega el stack con `-c githubRepo=<owner>/<repo>`, de modo que la política de confianza coincida con ese repositorio.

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
- La respuesta tiene `verdict` (`block` | `warn` | `ok`), `summary`, `findings`, `explanation` y `comment_markdown` (el comentario del PR, que empieza con `<!-- deploy-guardian:v1 -->`).
- Errores: `{"error": {"code", "message", "request_id"}}` con 400, 404, 413, 422 o 500.

## Estructura

```
src/guardian/   modelos, parsers, reglas (GD-001..005), analizador, render, explicación, cuota, handler
tests/          pruebas unitarias, golden y de contrato con pytest
infra/          stack de CDK (TypeScript)
web/            página estática de la demo (HTML/JS sin framework)
scripts/        local_server.py, guardian_pr.py y yaml_to_json.js (GitHub Action)
.github/        workflow deploy-guardian.yml
```

## Hoja de ruta

No forma parte del MVP: soporte para planes de Terraform, una ruta `POST /v1/analyze` protegida con IAM para otros clientes, y notificaciones.

## Licencia

MIT
