<!-- deploy-guardian:v1 -->

## 🛡️ Deploy Guardian — ⛔ Hay riesgos críticos

| 🔴 Críticos | 🟠 Altos | 🟡 Medios | 🔵 Bajos |
|:--:|:--:|:--:|:--:|
| 3 | 1 | 1 | 0 |

**Costo fijo mensual aproximado de lo que quedaría encendido: ~USD 45** _(estimación de referencia, no es tu factura)_

⚠️ La estimación supera tu umbral mensual de USD 20.

### Qué encontré
| | Regla | Recurso | Qué pasa | Cómo arreglarlo |
|---|---|---|---|---|
| 🔴 | GD-001 | `Uploads` (S3) | El bucket permite acceso público (Block Public Access desactivado) | Activa las 4 opciones de Block Public Access |
| 🔴 | GD-002 | `WebSg` (EC2) | El puerto 22 (tcp) acepta tráfico desde 0.0.0.0/0 | Limita el origen a tu propia IP o a otro grupo de seguridad |
| 🔴 | GD-005 | `Db` (RDS) | **Se reemplazará y se borrarán sus datos** | Cambia la propiedad que fuerza el reemplazo, o usa `RETAIN` y un snapshot |
| 🟠 | GD-004 | `NatGw` (EC2) | Cobra ~USD 33/mes aunque nadie lo use | Usa un endpoint de gateway para S3/DynamoDB o saca la función de la VPC. Si no necesitas salida a internet, elimínalo. |
| 🟡 | GD-004 | `Db` (RDS) | Cobra ~USD 12/mes aunque nadie lo use | Usa una opción serverless como DynamoDB, o elimina la instancia cuando no estés probando. |

<details><summary>💬 Explicación en lenguaje sencillo (generada con Amazon Nova Lite)</summary>

Fixed example explanation.

</details>

<sub>Las reglas son fijas y deciden la severidad; la IA solo explica. Valores que no pude verificar: 0. Versión 1 · [Cómo funciona](https://example.com/deploy-guardian)</sub>
